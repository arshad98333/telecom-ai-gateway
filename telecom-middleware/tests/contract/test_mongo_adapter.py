"""The parts of the MongoDB adapter only a real replica set can exercise.

The store contract suite proves both implementations agree. These do not: they cover the
code that has no in-memory counterpart at all, and that `coverage-mongo.toml` claims is
"all exercised there" while `repositories/mongo.py` sat at 90%.

The largest gap was `watch()` - the change stream. That is the supervisor's live approval
queue and one of the two reasons this system requires a replica set, and nothing was
running it. The rest are the error translations: a driver failure must arrive above this
module as StoreUnavailableError, because nothing above it imports pymongo.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest

from telecom_middleware.domain.errors import StoreUnavailableError
from telecom_middleware.domain.events import DomainEvent, EventType
from telecom_middleware.repositories.mongo import WATCHER_NAME, MongoStore
from telecom_middleware.repositories.schema import STREAM_TOKENS, missing_indexes
from telecom_middleware.repositories.session import current_session, with_session

pytestmark = pytest.mark.mongo


async def test_idempotent_transaction_rolls_back_domain_and_reservation(
    mongo_store: MongoStore,
) -> None:
    now = datetime.now(UTC)
    with pytest.raises(RuntimeError):
        async with mongo_store.idempotent_transaction():
            assert await mongo_store.idempotency.reserve(
                TENANT, "test", "crash", "hash", now=now, ttl_s=3600
            ) == ("new", None)
            async with mongo_store.transaction():
                await mongo_store.outbox.add(_event())
            raise RuntimeError("crash before recording replay result")
    assert await mongo_store.outbox.fetch_pending(limit=10) == []
    async with mongo_store.idempotent_transaction():
        assert await mongo_store.idempotency.reserve(
            TENANT, "test", "crash", "hash", now=now, ttl_s=3600
        ) == ("new", None)
        async with mongo_store.transaction():
            await mongo_store.outbox.add(_event())
        await mongo_store.idempotency.complete(TENANT, "test", "crash", {"created": True})
    async with mongo_store.idempotent_transaction():
        assert await mongo_store.idempotency.reserve(
            TENANT, "test", "crash", "hash", now=now, ttl_s=3600
        ) == ("completed", {"created": True})
    assert len(await mongo_store.outbox.fetch_pending(limit=10)) == 1


TENANT = "tenant-eu-1"

#: How long to let a change-stream cursor establish before writing the event it should
#: see. A local replica set needs a fraction of this; a hosted cluster over the internet
#: does not, and a race here looks like a broken watcher rather than a slow one.
CURSOR_OPEN_S = 3.0


def _uri() -> str:
    uri = os.environ.get("TELECOM_MW_MONGODB_URI")
    if not uri:
        pytest.fail("TELECOM_MW_MONGODB_URI is not set; these tests need a real replica set")
    return uri


def _event(sequence: int = 1) -> DomainEvent:
    return DomainEvent(
        event_id=f"EVT-{sequence:04d}",
        type=EventType.TICKET_CREATED,
        tenant_id=TENANT,
        sequence=sequence,
        occurred_at=datetime.now(UTC),
        correlation_id="corr-0001",
        subject="tickets/TCK-0001",
    )


@pytest.fixture
async def mongo_store(
    request: pytest.FixtureRequest, cleanup_client: Any
) -> AsyncIterator[MongoStore]:
    """A started store on its own database, dropped afterwards by the shared client."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = f"telecom_adapter_{abs(hash(request.node.nodeid)) % 10_000_000}"
    client: Any = AsyncIOMotorClient(_uri(), uuidRepresentation="standard")
    store = MongoStore(client, name)
    await store.start()
    try:
        yield store
    finally:
        await store.close()
        await cleanup_client.drop_database(name)


# --- the change stream ----------------------------------------------------------------


async def test_the_watcher_delivers_an_event_written_to_the_outbox(
    mongo_store: MongoStore,
) -> None:
    """An insert reaches a subscriber, without anyone polling for it."""
    watcher = mongo_store.watch()
    received: list[DomainEvent] = []

    async def consume() -> None:
        async for event in watcher:
            received.append(event)
            return

    task = asyncio.create_task(consume())
    # The stream has to be open before the write, or there is nothing to observe, and no
    # callback says "watching now". Generous, because this also runs against a cluster on
    # the other side of the internet where opening a cursor is not instant.
    await asyncio.sleep(CURSOR_OPEN_S)

    written = _event()
    await mongo_store.outbox.add(written)

    try:
        await asyncio.wait_for(task, timeout=20)
    finally:
        await watcher.aclose()

    assert [event.event_id for event in received] == [written.event_id]
    assert received[0].type is EventType.TICKET_CREATED


async def test_the_watcher_records_where_it_got_to(mongo_store: MongoStore) -> None:
    """The resume token is stored, so a restart continues instead of replaying a day.

    It is written *after* the yield, which means it lands when the consumer asks for the
    next event rather than when it receives this one. That makes delivery at least once:
    a subscriber that stops on an event sees it again after a restart. Taking two events
    is therefore what proves the token is written at all.
    """
    watcher = mongo_store.watch()
    events = watcher.__aiter__()

    first: asyncio.Task[DomainEvent] = asyncio.create_task(events.__anext__())
    # No callback says "the cursor is open", so this waits for it before writing.
    await asyncio.sleep(CURSOR_OPEN_S)
    await mongo_store.outbox.add(_event(sequence=2))
    assert (await asyncio.wait_for(first, timeout=20)).sequence == 2

    # Asking for the next one resumes the generator past the yield, which is where the
    # token for the first event is committed.
    second: asyncio.Task[DomainEvent] = asyncio.create_task(events.__anext__())
    await asyncio.sleep(1.0)
    await mongo_store.outbox.add(_event(sequence=3))
    try:
        assert (await asyncio.wait_for(second, timeout=20)).sequence == 3
    finally:
        await watcher.aclose()

    stored = await mongo_store.database[STREAM_TOKENS.name].find_one({"watcher": WATCHER_NAME})

    assert stored is not None, "no resume token was written"
    assert stored.get("token") is not None


async def test_a_driver_failure_in_the_stream_is_translated(mongo_store: MongoStore) -> None:
    """Including the resume-token read, which used to sit outside the translation."""
    await mongo_store.close()

    with pytest.raises(StoreUnavailableError, match="change stream failed"):
        async for _ in mongo_store.watch():
            pass


# --- the error translations -------------------------------------------------------------


async def test_a_schema_failure_is_translated(mongo_store: MongoStore) -> None:
    await mongo_store.close()

    with pytest.raises(StoreUnavailableError, match="could not apply the database schema"):
        await mongo_store.start()


async def test_a_ping_failure_is_translated(mongo_store: MongoStore) -> None:
    await mongo_store.close()

    with pytest.raises(StoreUnavailableError, match="database did not answer"):
        await mongo_store.ping()


async def test_a_transaction_failure_is_translated(mongo_store: MongoStore) -> None:
    # A write inside the transaction against a closed client fails at the driver, which
    # is the shape of a primary stepping down mid-commit.
    with pytest.raises(StoreUnavailableError, match="transaction failed"):
        async with mongo_store.transaction():
            await mongo_store.close()
            await mongo_store.outbox.add(_event(sequence=3))


# --- the transaction, and the ambient session it sets ------------------------------------


async def test_a_transaction_commits_its_writes_together(mongo_store: MongoStore) -> None:
    async with mongo_store.transaction():
        assert current_session() is not None
        # Every repository call inside the block picks the session up from here.
        assert "session" in with_session({})
        await mongo_store.outbox.add(_event(sequence=4))

    assert current_session() is None
    pending = await mongo_store.outbox.fetch_pending(limit=10)
    assert [event.sequence for event in pending] == [4]


async def test_publishing_is_a_no_op_because_the_change_stream_delivers(
    mongo_store: MongoStore,
) -> None:
    # Present so callers need no branch on which store they hold.
    await mongo_store.publish(_event(sequence=5))

    assert await mongo_store.outbox.fetch_pending(limit=10) == []


# --- the schema helpers -------------------------------------------------------------------


async def test_applying_the_schema_twice_updates_the_validators_in_place(
    mongo_store: MongoStore,
) -> None:
    # The collections exist after the fixture, so this run takes the collMod branch
    # rather than the create branch. It has to be safe: it runs on every boot.
    await mongo_store.start()

    assert await missing_indexes(mongo_store.database) == {}


async def test_a_database_with_no_collections_reports_every_index_as_missing(
    cleanup_client: Any,
) -> None:
    gaps = await missing_indexes(cleanup_client["telecom_adapter_absent"])

    assert gaps, "an empty database is missing every declared index"
    assert "customers" in gaps
