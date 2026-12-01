"""Evidence across six evaluation axes; no model scores inferred from scripted calls."""

from __future__ import annotations

from time import perf_counter
from typing import Any

import httpx
from pydantic import ValidationError

from telecom_mcp.api.container import Application
from telecom_mcp.api.http_app import build_http_app
from telecom_mcp.api.server import TelecomMCPServer, describe
from telecom_mcp.api.tokens import ContextTokenSource
from telecom_mcp.domain.ports import UUIDGenerator
from telecom_mcp.domain.tools import TOOL_SPECS

DIMENSIONS = {
    "selection": "Tool selection and argument accuracy",
    "journeys": "Multi-step task completion",
    "descriptions": "Tool description clarity",
    "protocol": "Protocol / integration behavior",
    "security": "Security boundaries",
    "reliability": "Production reliability",
}


def evidence(
    case_id: str,
    dimension: str,
    domain: str,
    expected: Any,
    actual: Any,
    *,
    tool: str = "—",
    latency_ms: float = 0,
) -> dict[str, Any]:
    return {
        "id": case_id,
        "dimension": dimension,
        "domain": domain,
        "tool": tool,
        "expected": expected,
        "actual": actual,
        "passed": actual == expected,
        "latency_ms": round(latency_ms, 3),
    }


def catalogue_evidence() -> list[dict[str, Any]]:
    results = []
    for spec in TOOL_SPECS:
        schema = describe(spec).inputSchema
        # A transparent editorial rubric, not a claim of human or model comprehension.
        actual = {
            "purpose_present": len(spec.description.split()) >= 8,
            "customer_scope_required": "cx_id" in schema.get("required", []),
            "write_key_explained": not spec.is_write or "idempotency key" in spec.description,
            "approval_boundary_explained": not spec.requires_human_approval
            or ("approval" in spec.description and "no money" in spec.description.lower()),
        }
        results.append(
            evidence(
                f"description-{spec.name}",
                "descriptions",
                "tool catalogue",
                dict.fromkeys(actual, True),
                actual,
                tool=spec.name,
            )
        )
        rejected = False
        try:
            spec.input_model.model_validate({"cx_id": "not-a-customer", "unexpected": True})
        except ValidationError:
            rejected = True
        results.append(
            evidence(
                f"invalid-arguments-{spec.name}",
                "selection",
                "argument validation",
                True,
                rejected,
                tool=spec.name,
            )
        )
    return results


async def wire_evidence(application: Application, token: str) -> list[dict[str, Any]]:
    """Exercise the actual MCP HTTP stack and state-dependent telecom journeys in-process."""
    server = TelecomMCPServer(
        application,
        tokens=ContextTokenSource(),
        id_generator=UUIDGenerator(),
    )
    http_app = build_http_app(application, server)
    results: list[dict[str, Any]] = []
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}
    async with (
        http_app.router.lifespan_context(http_app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=http_app), base_url="http://eval"
        ) as client,
    ):

        async def rpc(method: str, params: dict[str, Any]) -> dict[str, Any]:
            response = await client.post(
                "/mcp/",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": method,
                    "params": params,
                },
            )
            response.raise_for_status()
            return dict(response.json())

        async def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            response = await rpc("tools/call", {"name": name, "arguments": arguments})
            return dict(response.get("result", {}))

        initialized = await rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "telecom-evals", "version": "2.0"},
            },
        )
        results.append(
            evidence(
                "initialize",
                "protocol",
                "MCP handshake",
                True,
                bool(initialized.get("result", {}).get("protocolVersion")),
            )
        )
        listed = await rpc("tools/list", {})
        results.append(
            evidence(
                "catalogue",
                "protocol",
                "MCP discovery",
                sorted(s.name for s in TOOL_SPECS),
                sorted(t["name"] for t in listed["result"]["tools"]),
            )
        )
        invalid_request = await rpc("tools/call", {})
        results.append(
            evidence(
                "invalid-request",
                "protocol",
                "JSON-RPC errors",
                -32602,
                invalid_request.get("error", {}).get("code"),
            )
        )
        invalid = await call("get_invoice_summary", {"cx_id": "CX-1234", "limit": 99999})
        results.append(
            evidence(
                "wire-invalid-arguments",
                "selection",
                "billing",
                True,
                invalid.get("isError", False),
            )
        )
        for name, auth in [("anonymous", {}), ("forged", {"Authorization": "Bearer x.y.z"})]:
            response = await client.post("/mcp/", headers=auth, json={})
            results.append(
                evidence(f"wire-{name}", "security", "identity", 401, response.status_code)
            )
        response = await client.get("/metrics", headers=headers)
        results.append(
            evidence(
                "operations-isolation",
                "security",
                "privileged telemetry",
                403,
                response.status_code,
            )
        )
        response = await client.get("/readyz")
        results.append(
            evidence("readiness", "reliability", "service health", 200, response.status_code)
        )

        customer = {"cx_id": "CX-1234"}
        started = perf_counter()
        network = (await call("get_network_status", customer)).get("structuredContent", {})
        invoices = (await call("get_invoice_summary", customer)).get("structuredContent", {})
        invoice_list = invoices.get("invoices", [])
        invoice_id = invoice_list[0]["invoice_id"] if invoice_list else "missing"
        refund = (
            await call(
                "request_refund_approval",
                {
                    **customer,
                    "invoice_id": invoice_id,
                    "amount": "4.50",
                    "currency": "GBP",
                    "reason": "service_outage",
                    "justification": f"Incident {network.get('incident_id')}",
                    "idempotency_key": "journey-refund",
                },
            )
        ).get("structuredContent", {})
        results.append(
            evidence(
                "outage-to-compensation",
                "journeys",
                "outage compensation",
                {
                    "incident_found": True,
                    "invoice_found": True,
                    "state": "pending_approval",
                    "money_moved": False,
                },
                {
                    "incident_found": bool(network.get("incident_id")),
                    "invoice_found": bool(invoice_list),
                    "state": refund.get("state"),
                    "money_moved": refund.get("money_moved"),
                },
                latency_ms=(perf_counter() - started) * 1000,
            )
        )

        started = perf_counter()
        order = (await call("get_order_status", {**customer, "order_id": "ORD-9001"})).get(
            "structuredContent", {}
        )
        orders = order.get("orders", [])
        state = orders[0]["state"] if orders else "missing"
        ticket_arguments = {
            **customer,
            "category": "order",
            "subject": "Router delivery follow-up",
            "description": f"ORD-9001 is {state}; customer requests delivery support.",
            "idempotency_key": "journey-router-ticket",
        }
        ticket = (await call("create_support_ticket", ticket_arguments)).get(
            "structuredContent", {}
        )
        replay = (await call("create_support_ticket", ticket_arguments)).get(
            "structuredContent", {}
        )
        results.append(
            evidence(
                "router-to-support",
                "journeys",
                "router fulfilment",
                {"order_state": "dispatched", "ticket_state": "open", "same_ticket": True},
                {
                    "order_state": state,
                    "ticket_state": ticket.get("state"),
                    "same_ticket": bool(ticket.get("ticket_id"))
                    and ticket.get("ticket_id") == replay.get("ticket_id"),
                },
                latency_ms=(perf_counter() - started) * 1000,
            )
        )
        results.append(
            evidence(
                "wire-replay",
                "reliability",
                "duplicate contact prevention",
                True,
                replay.get("deduplicated"),
            )
        )
    return results


def summarize_dimensions(results: list[dict[str, Any]]) -> dict[str, Any]:
    notes = {
        "selection": "Tool contracts and schema checks. Recorded model scores shown separately.",
        "journeys": "Scripted, state-dependent MCP journeys; not autonomous model task completion.",
        "descriptions": "Four-rule metadata rubric; comprehension needs model/user studies.",
        "protocol": "Real SDK and ASGI HTTP stack; deployment probe separately tests public HTTPS.",
        "security": "Synthetic identity, account isolation, refund limits and operations access.",
        "reliability": "Readiness and safe replay; not a load test or production availability SLO.",
    }
    return {
        key: {
            "label": label,
            "passed": sum(r["passed"] for r in results if r["dimension"] == key),
            "total": sum(r["dimension"] == key for r in results),
            "scope": notes[key],
        }
        for key, label in DIMENSIONS.items()
    }
