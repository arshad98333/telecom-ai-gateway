import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from telecom_mcp.evaluations import __main__ as cli
from telecom_mcp.evaluations.runner import _at


async def test_evaluation_cli_writes_report_and_returns_nonzero_on_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "nested" / "report.json"
    monkeypatch.setattr(sys, "argv", ["evaluate", "--output", str(output)])
    monkeypatch.setattr(cli, "evaluate", AsyncMock(return_value={"passed": 11, "total": 12}))
    # The CLI owns its event loop; do not replace pytest-asyncio's loop policy.
    assert await asyncio.to_thread(cli.main) == 1
    assert json.loads(output.read_text()) == {"passed": 11, "total": 12}


async def test_evaluation_cli_success_is_machine_readable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["evaluate", "--output", str(output)])
    monkeypatch.setattr(cli, "evaluate", AsyncMock(return_value={"passed": 12, "total": 12}))
    assert await asyncio.to_thread(cli.main) == 0
    assert json.loads(output.read_text())["passed"] == 12


def test_missing_expected_fields_fail_closed() -> None:
    assert _at({"orders": []}, "orders.0.state") is None
    assert _at({"total": "63.00"}, "missing") is None
