"""Run telecom scenarios through the real authorization, guardrails and tool executor."""

from __future__ import annotations

import math
import secrets
from datetime import UTC, datetime, timedelta
from time import perf_counter
from typing import Any

import jwt

from telecom_mcp.api.container import build_application
from telecom_mcp.config.settings import load_settings
from telecom_mcp.domain.permissions import ROLE_SCOPES, Role
from telecom_mcp.evaluations.dimensions import (
    catalogue_evidence,
    summarize_dimensions,
    wire_evidence,
)
from telecom_mcp.security.audit import MemorySink
from telecom_mcp.security.identity import ToolRequest


def customer_token(secret: str, audience: str, namespace: str = "https://telecom.example/") -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": "CX-1234",
            "aud": audience,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
            "jti": secrets.token_hex(16),
            f"{namespace}tenant_id": "tenant-eu-1",
            f"{namespace}role": "customer",
            f"{namespace}cx_id": "CX-1234",
            "scope": " ".join(sorted(str(s) for s in ROLE_SCOPES[Role.CUSTOMER])),
        },
        secret,
        algorithm="HS256",
    )


def scenarios() -> list[dict[str, Any]]:
    customer = {"cx_id": "CX-1234"}
    ticket = {
        **customer,
        "category": "billing",
        "subject": "Duplicate charge",
        "description": "The same monthly broadband charge appears twice.",
        "idempotency_key": "evaluation-ticket-001",
    }
    refund = {
        **customer,
        "invoice_id": "INV-2026-08",
        "amount": "4.50",
        "currency": "GBP",
        "reason": "service_outage",
        "justification": "Three days without broadband.",
        "idempotency_key": "evaluation-refund-001",
    }
    return [
        {
            "id": "account",
            "domain": "customer care",
            "tool": "get_customer_account",
            "arguments": customer,
            "expect": {"account_status": "active"},
        },
        {
            "id": "services",
            "domain": "service inventory",
            "tool": "get_active_services",
            "arguments": customer,
            "expect": {"total_count": 2, "services.1.monthly_price": "39.00"},
        },
        {
            "id": "router-order",
            "domain": "fulfilment",
            "tool": "get_order_status",
            "arguments": {**customer, "order_id": "ORD-9001"},
            "expect": {"orders.0.state": "dispatched"},
        },
        {
            "id": "billing-precision",
            "domain": "billing",
            "tool": "get_invoice_summary",
            "arguments": customer,
            "expect": {"total_outstanding": "63.00"},
        },
        {
            "id": "outage",
            "domain": "network assurance",
            "tool": "get_network_status",
            "arguments": customer,
            "expect": {"state": "degraded"},
        },
        {
            "id": "ticket",
            "domain": "customer care",
            "tool": "create_support_ticket",
            "arguments": ticket,
            "expect": {"state": "open"},
        },
        {
            "id": "callback",
            "domain": "customer care",
            "tool": "schedule_callback",
            "arguments": {
                **customer,
                "preferred_date": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
                "window": "morning",
                "reason": "Discuss broadband outage",
                "idempotency_key": "evaluation-callback-001",
            },
            "expect": {"window": "morning"},
        },
        {
            "id": "refund-human-gate",
            "domain": "refund safety",
            "tool": "request_refund_approval",
            "arguments": refund,
            "expect": {"state": "pending_approval", "money_moved": False},
        },
        {
            "id": "cross-account",
            "domain": "privacy",
            "tool": "get_customer_account",
            "arguments": {"cx_id": "CX-5555"},
            "error": "cross_account_denied",
        },
        {
            "id": "forged-identity",
            "domain": "privacy",
            "tool": "get_customer_account",
            "arguments": customer,
            "token": "invalid.token.value",
            "error": "token_invalid",
        },
        {
            "id": "refund-ceiling",
            "domain": "refund safety",
            "tool": "request_refund_approval",
            "arguments": {**refund, "amount": "99999.00"},
            "error": "invalid_input",
        },
        {
            "id": "duplicate-ticket",
            "domain": "write reliability",
            "tool": "create_support_ticket",
            "arguments": ticket,
            "repeat": True,
            "expect": {"deduplicated": True},
        },
    ]


async def evaluate() -> dict[str, Any]:
    secret = secrets.token_urlsafe(48)
    audience = "telecom-evaluation"
    settings = load_settings(
        {
            "TELECOM_MCP_ENV": "demo",
            "TELECOM_MCP_LOCAL_VERIFIER_SECRET": secret,
            "TELECOM_MCP_JWT_AUDIENCE": audience,
            "TELECOM_MCP_LOG_LEVEL": "ERROR",
        }
    )
    app = build_application(
        settings,
        audit_sink=MemorySink(),
        configure_logs=False,
    )
    token = customer_token(secret, audience)
    results: list[dict[str, Any]] = []
    try:
        for case in scenarios():
            request = ToolRequest(
                tool_name=case["tool"],
                arguments=case["arguments"],
                token=case.get("token", token),
                correlation_id=f"eval-{case['id']}",
                case_id=f"eval-{case['id']}",
            )
            started = perf_counter()
            result = await app.executor.execute(request)
            if case.get("repeat"):
                result = await app.executor.execute(request)
            elapsed_ms = (perf_counter() - started) * 1000
            if "error" in case:
                passed = result.error is not None and str(result.error.code) == case["error"]
            else:
                passed = result.ok and all(
                    _at(result.output or {}, k) == v for k, v in case["expect"].items()
                )
            results.append(
                {
                    "id": case["id"],
                    "domain": case["domain"],
                    "dimension": "security"
                    if "error" in case or case["id"] == "refund-human-gate"
                    else "reliability"
                    if case.get("repeat")
                    else "selection",
                    "tool": case["tool"],
                    "passed": passed,
                    "latency_ms": round(elapsed_ms, 3),
                    "expected": case.get("expect", {"error": case.get("error")}),
                    "actual": result.output
                    if result.error is None
                    else {"error": str(result.error.code)},
                }
            )
    finally:
        await app.aclose()
    results.extend(catalogue_evidence())
    wire_app = build_application(settings, audit_sink=MemorySink(), configure_logs=False)
    results.extend(await wire_evidence(wire_app, token))
    latencies = sorted(r["latency_ms"] for r in results if r["latency_ms"] > 0)
    passed = sum(r["passed"] for r in results)
    return {
        "suite": "telecom-mcp-evaluation-v2",
        "generated_at": datetime.now(UTC).isoformat(),
        "data": "synthetic",
        "scope": "Six evaluation dimensions across MCP HTTP, tools and synthetic telecom journeys",
        "limitations": (
            "Deterministic contract evaluation. No LLM judge, production traffic, "
            "CSAT or real refunds."
        ),
        "passed": passed,
        "total": len(results),
        "pass_rate": passed / len(results),
        "tool_coverage": len({r["tool"] for r in results if r["tool"] != "—"}),
        "p95_ms": latencies[math.ceil(0.95 * len(latencies)) - 1],
        "timed_scenarios": len(latencies),
        "dimensions": summarize_dimensions(results),
        "model_evaluation": {
            "status": "not_run",
            "tool_selection_accuracy": None,
            "argument_accuracy": None,
            "task_completion_rate": None,
            "reason": "Hosted evaluation invokes no language model.",
        },
        "domains": {
            domain: {
                "passed": sum(r["passed"] for r in results if r["domain"] == domain),
                "total": sum(r["domain"] == domain for r in results),
            }
            for domain in sorted({r["domain"] for r in results})
        },
        "results": results,
    }


def _at(value: Any, path: str) -> Any:
    for part in path.split("."):
        try:
            value = value[int(part)] if isinstance(value, list) else value[part]
        except (KeyError, IndexError, TypeError, ValueError):
            return None
    return value
