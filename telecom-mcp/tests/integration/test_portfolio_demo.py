import httpx
import pytest

from telecom_mcp.api.http_app import build_http_app
from telecom_mcp.api.server import TelecomMCPServer
from telecom_mcp.api.tokens import ContextTokenSource
from telecom_mcp.evaluations.runner import evaluate
from tests.factory import build_test_application
from tests.fakes import SequentialIds


async def test_telecom_evaluations_pass_with_evidence() -> None:
    report = await evaluate()
    assert report["passed"] == report["total"] == 39
    assert report["tool_coverage"] == 8
    assert report["domains"]["privacy"]["passed"] == 2
    assert report["p95_ms"] >= 0
    assert len(report["dimensions"]) == 6
    assert report["dimensions"]["journeys"]["passed"] == 2
    assert report["model_evaluation"]["tool_selection_accuracy"] is None
    assert sum(d["total"] for d in report["dimensions"].values()) == report["total"]


async def test_demo_requires_identity_and_exposes_only_synthetic_summary() -> None:
    harness = build_test_application(TELECOM_MCP_ENV="demo")
    server = TelecomMCPServer(
        harness.app, tokens=ContextTokenSource(), id_generator=SequentialIds()
    )
    app = build_http_app(harness.app, server)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        assert (await client.get("/")).status_code == 200
        assert (await client.get("/demo.js")).status_code == 200
        for path in ["/docs", "/docs/"]:
            docs = await client.get(path)
            assert docs.status_code == 200
            assert "The gateway and the systems behind it." in docs.text
            assert "frame-ancestors 'none'" in docs.headers["content-security-policy"]
        assert (await client.get("/docs.css")).headers["content-type"].startswith("text/css")
        for path in ["/connect", "/connect/"]:
            guide = await client.get(path)
            assert guide.status_code == 200
            assert 'id="configuration"' in guide.text and "readonly" in guide.text
            guide_text = " ".join(guide.text.split())
            assert "Bearer" in guide_text and "10 minutes" in guide_text
            assert "frame-ancestors 'none'" in guide.headers["content-security-policy"]
        for path, media_type in {
            "/site.css": "text/css",
            "/site.js": "text/javascript",
            "/connect.js": "text/javascript",
            "/fraunces.ttf": "font/ttf",
        }.items():
            asset = await client.get(path)
            assert asset.status_code == 200
            assert asset.headers["content-type"].startswith(media_type)
            assert asset.headers["x-content-type-options"] == "nosniff"
        assert (await client.get("/settings.py")).status_code == 404
        for header in [{}, {"Authorization": "Bearer x.y.z"}]:
            assert (await client.post("/mcp/", headers=header, json={})).status_code == 401
            assert (await client.get("/metrics", headers=header)).status_code == 401
        session = (await client.post("/demo/session")).json()
        headers = {
            "Authorization": f"Bearer {session['access_token']}",
            "Accept": "application/json, text/event-stream",
        }
        result = await client.post(
            "/mcp/", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        )
        assert len(result.json()["result"]["tools"]) == 8
        assert (await client.get("/kpi", headers=headers)).status_code == 403
        recorded = (await client.get("/demo/model-evaluation")).json()
        assert recorded["status"] == "completed"
        assert recorded["model"] == "gpt-5.4-mini"
        assert recorded["selection"]["total"] == len(recorded["results"])
        assert recorded["multi_step"] == {"passed": 2, "total": 2}
        summary = (await client.get("/demo/kpis")).json()
        assert summary["data"] == "synthetic" and summary["success_rate"] is None
        report = (await client.post("/demo/evaluations")).json()
        assert report["passed"] == 39
        cached = (await client.post("/demo/evaluations")).json()
        assert cached["generated_at"] == report["generated_at"]


@pytest.mark.parametrize("env", ["staging", "production"])
async def test_shared_environment_rejects_developer_settings(env: str) -> None:
    from telecom_mcp.domain.errors import ConfigurationError

    with pytest.raises(ConfigurationError):
        build_test_application(TELECOM_MCP_ENV=env)
