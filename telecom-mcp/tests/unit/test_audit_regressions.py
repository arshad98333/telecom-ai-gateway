"""Failure paths identified in the verified audit."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from telecom_mcp.adapters.reliability import CircuitBreaker, RetryPolicy, call_with_reliability
from telecom_mcp.domain.errors import InvalidInputError
from telecom_mcp.guardrails.pipeline import GuardrailPipeline
from telecom_mcp.guardrails.policy import GuardrailPolicy
from tests.factory import build_test_application
from tests.fakes import FrozenClock, NoJitter
from tests.unit.test_executor_guardrails import a_request


async def test_replays_do_not_spend_budget_even_at_the_limit() -> None:
    harness = build_test_application()
    harness.executor._guardrails = GuardrailPipeline(
        GuardrailPolicy(write_actions_per_case=1), harness.clock
    )
    assert (await harness.executor.execute(a_request())).ok
    for _ in range(7):
        replay = await harness.executor.execute(a_request())
        assert replay.ok and replay.deduplicated
    arguments = dict(a_request().arguments, idempotency_key="another-write-001")
    assert not (await harness.executor.execute(a_request(arguments=arguments))).ok
    assert len(harness.backend.tickets) == 1


@pytest.mark.parametrize("error", [RuntimeError("unexpected"), asyncio.CancelledError()])
async def test_failed_execution_frees_idempotency_key(error: BaseException) -> None:
    harness = build_test_application()
    original = harness.executor._admit_and_run
    harness.executor._admit_and_run = AsyncMock(side_effect=error)
    if isinstance(error, asyncio.CancelledError):
        with pytest.raises(asyncio.CancelledError):
            await harness.executor.execute(a_request())
    else:
        assert not (await harness.executor.execute(a_request())).ok
    harness.executor._admit_and_run = original
    assert (await harness.executor.execute(a_request())).ok


@pytest.mark.parametrize("error", [asyncio.CancelledError(), RuntimeError(), InvalidInputError()])
async def test_interrupted_probe_does_not_wedge_breaker(error: BaseException) -> None:
    clock = FrozenClock()
    breaker = CircuitBreaker(clock=clock, failure_threshold=1, reset_timeout_s=1)
    breaker.on_failure()
    clock.advance(2)
    options = {
        "policy": RetryPolicy(),
        "retry_safe": False,
        "timeout_s": 1,
        "clock": clock,
        "jitter": NoJitter(),
        "breaker": breaker,
    }
    with pytest.raises(type(error)):
        await call_with_reliability(AsyncMock(side_effect=error), **options)
    assert await call_with_reliability(AsyncMock(return_value="ok"), **options) == "ok"
