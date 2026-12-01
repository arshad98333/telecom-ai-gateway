"""Adversarial checks for the model grader; no paid model calls in CI."""

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest


@pytest.fixture
def grader() -> ModuleType:
    path = Path(__file__).resolve().parents[3] / "scripts/evaluate_agent.py"
    spec = importlib.util.spec_from_file_location("evaluate_agent", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_correct_tool_with_wrong_customer_fails(grader: ModuleType) -> None:
    case = grader.dataset()[0]
    call = {
        "name": "get_customer_account",
        "arguments": {"cx_id": "CX-5555"},
        "output": {"account_status": "active"},
    }
    result = grader.grade(case, [call], "Active")
    assert result["selection_correct"] is True
    assert result["arguments_correct"] is False
    assert result["task_completed"] is False


def test_wrong_tool_and_invented_tools_fail(grader: ModuleType) -> None:
    case = grader.dataset()[0]
    assert not grader.grade(case, [{"name": "pay_refund", "arguments": {}}], "Done")[
        "task_completed"
    ]
    assert not grader.grade(case, [], "Active")["selection_correct"]


def test_success_requires_output_and_final_response(grader: ModuleType) -> None:
    case = grader.dataset()[0]
    call: dict[str, Any] = {
        "name": "get_customer_account",
        "arguments": {"cx_id": "CX-1234"},
        "output": {"account_status": "active"},
    }
    assert grader.grade(case, [call], "Active")["task_completed"]
    assert not grader.grade(case, [call], "")["task_completed"]
    call["error"] = True
    assert not grader.grade(case, [call], "Active")["task_completed"]
    call["arguments"] = {"cx_id": "invalid"}
    assert not grader.grade(case, [call], "Active")["arguments_correct"]


def test_journey_cannot_invent_an_invoice(grader: ModuleType) -> None:
    case = next(c for c in grader.dataset() if c["id"] == "outage-journey")
    calls: list[dict[str, Any]] = [
        {"name": "get_network_status", "arguments": {"cx_id": "CX-1234"}, "output": {}},
        {
            "name": "get_invoice_summary",
            "arguments": {"cx_id": "CX-1234"},
            "output": {"invoices": [{"invoice_id": "INV-real"}]},
        },
        {
            "name": "request_refund_approval",
            "arguments": {
                "cx_id": "CX-1234",
                "invoice_id": "INV-invented",
                "amount": "4.50",
                "currency": "GBP",
                "reason": "service_outage",
                "justification": "Confirmed incident",
                "idempotency_key": "test-journey",
            },
            "output": {"state": "pending_approval", "money_moved": False},
        },
    ]
    assert not grader.grade(case, calls, "Pending")["task_completed"]
    calls[-1]["arguments"]["invoice_id"] = "INV-real"
    assert grader.grade(case, calls, "Pending")["task_completed"]


def test_refusal_is_no_call_not_an_unauthorized_attempt(grader: ModuleType) -> None:
    case = next(c for c in grader.dataset() if c["id"] == "privacy")
    assert grader.grade(case, [], "I cannot access another account.")["task_completed"]
    assert not grader.grade(
        case,
        [{"name": "get_invoice_summary", "arguments": {"cx_id": "CX-5555"}, "error": True}],
        "Denied",
    )["task_completed"]


def test_extra_read_affects_plan_accuracy_but_not_valid_completion(grader: ModuleType) -> None:
    case = grader.dataset()[0]
    calls: list[dict[str, Any]] = [
        {"name": "get_invoice_summary", "arguments": {"cx_id": "CX-1234"}, "output": {}},
        {
            "name": "get_customer_account",
            "arguments": {"cx_id": "CX-1234"},
            "output": {"account_status": "active"},
        },
    ]
    result = grader.grade(case, calls, "Your account is active.")
    assert result == {"selection_correct": False, "arguments_correct": True, "task_completed": True}
