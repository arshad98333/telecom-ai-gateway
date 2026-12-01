"""Public portfolio surface. Registered only with the synthetic-only demo profile."""

from __future__ import annotations

import asyncio
import json
from importlib.resources import files
from time import monotonic
from typing import Any

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

from telecom_mcp.api.container import Application
from telecom_mcp.domain.ports import SystemClock
from telecom_mcp.evaluations.runner import customer_token, evaluate
from telecom_mcp.guardrails.policy import GuardrailPolicy
from telecom_mcp.guardrails.rate_limit import RateLimiter


def demo_routes(application: Application) -> list[Route]:
    limiter = RateLimiter(
        GuardrailPolicy(rate_limit_per_minute=30, rate_limit_burst=10), SystemClock()
    )
    evaluation_lock = asyncio.Lock()
    report: dict[str, Any] | None = None
    evaluated_at = 0.0

    async def page(request: Request) -> Response:
        filename = "docs.html" if request.url.path.rstrip("/") == "/docs" else "demo.html"
        content = files("telecom_mcp.api").joinpath(f"static/{filename}").read_text("utf-8")
        return HTMLResponse(
            content,
            headers={
                "X-Frame-Options": "DENY",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": (
                    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                    "frame-ancestors 'none'; base-uri 'none'"
                ),
            },
        )

    async def script(_request: Request) -> Response:
        content = files("telecom_mcp.api").joinpath("static/demo.js").read_text("utf-8")
        return Response(
            content, media_type="text/javascript", headers={"X-Content-Type-Options": "nosniff"}
        )

    async def stylesheet(_request: Request) -> Response:
        content = files("telecom_mcp.api").joinpath("static/docs.css").read_text("utf-8")
        return Response(
            content, media_type="text/css", headers={"X-Content-Type-Options": "nosniff"}
        )

    async def model_evaluation(_request: Request) -> Response:
        content = (
            files("telecom_mcp.api").joinpath("static/model-evaluation.json").read_text("utf-8")
        )
        return JSONResponse(json.loads(content), headers={"Cache-Control": "no-cache"})

    async def session(_request: Request) -> Response:
        if not limiter.check("demo", "session-issuance").allowed:
            return JSONResponse({"error": "Please retry shortly."}, status_code=429)
        settings = application.settings
        assert settings.local_verifier_secret is not None
        token = customer_token(
            settings.local_verifier_secret.get_secret_value(),
            settings.jwt_audience or "telecom-demo",
            settings.claim_namespace,
        )
        return JSONResponse(
            {
                "access_token": token,
                "expires_in": 600,
                "data": "synthetic",
                "customer": "CX-1234",
                "role": "customer",
            },
            headers={"Cache-Control": "no-store"},
        )

    async def evaluations(_request: Request) -> Response:
        nonlocal report, evaluated_at
        if not limiter.check("demo", "evaluations").allowed:
            return JSONResponse({"error": "Please retry shortly."}, status_code=429)
        async with evaluation_lock:
            if report is None or monotonic() - evaluated_at > 60:
                report = await evaluate()
                evaluated_at = monotonic()
        return JSONResponse(report, headers={"Cache-Control": "no-store"})

    async def kpis(_request: Request) -> Response:
        counters = application.metrics.snapshot().get("tool_calls_total", {})
        total = sum(counters.values())
        successful = sum(
            v for k, v in counters.items() if dict(k).get("outcome") in {"ok", "deduplicated"}
        )
        replays = sum(v for k, v in counters.items() if dict(k).get("outcome") == "deduplicated")
        approvals = sum(
            v
            for k, v in counters.items()
            if dict(k).get("tool") == "request_refund_approval" and dict(k).get("outcome") == "ok"
        )
        return JSONResponse(
            {
                "data": "synthetic",
                "window": "since this replica started",
                "tool_calls": total,
                "successful_calls": successful,
                "success_rate": successful / total if total else None,
                "deduplicated_writes": replays,
                "refund_approval_handoffs": approvals,
                "money_moved": 0,
                "evaluations": report,
            },
            headers={"Cache-Control": "no-store"},
        )

    return [
        Route("/", page),
        Route("/docs", page),
        Route("/docs/", page),
        Route("/docs.css", stylesheet),
        Route("/demo/model-evaluation", model_evaluation),
        Route("/demo.js", script),
        Route("/demo/session", session, methods=["POST"]),
        Route("/demo/evaluations", evaluations, methods=["POST"]),
        Route("/demo/kpis", kpis),
    ]
