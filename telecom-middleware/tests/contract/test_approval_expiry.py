from datetime import timedelta
from typing import Any

import pytest

from telecom_middleware.domain.models import ApprovalState
from tests.builders import NOW, TENANT, approval


@pytest.mark.parametrize("offset", [0, 1])
async def test_expiry_is_enforced_atomically_and_on_reads(store: Any, offset: int) -> None:
    request = approval(expires_at=NOW)
    await store.approvals.insert(request)
    now = NOW + timedelta(seconds=offset)
    decision = {
        "decided_at": now,
        "decided_by": "supervisor",
        "decided_by_role": "supervisor_approver",
        "decision": "approved",
    }
    assert (
        await store.approvals.decide(
            TENANT, request.request_id, decision=decision, state=ApprovalState.APPROVED
        )
        is None
    )
    found = await store.approvals.get(TENANT, request.request_id, now=now)
    assert found.state is ApprovalState.EXPIRED
    assert await store.approvals.list_pending(TENANT, limit=20, now=now) == ([], 0)


async def test_approval_remains_actionable_before_expiry(store: Any) -> None:
    request = approval(expires_at=NOW + timedelta(seconds=1))
    await store.approvals.insert(request)
    rows, total = await store.approvals.list_pending(TENANT, limit=1, now=NOW)
    assert total == 1 and rows[0].state is ApprovalState.PENDING
