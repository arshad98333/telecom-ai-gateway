# Perito telecom support control plane

Authorized MCP tools in front of a telecom API. The tool server decides **who may call**;
the API decides **what is true**. Refunds stop at a human.

**Who:** [docs/AUDIENCE.md](docs/AUDIENCE.md)  
**How:** [docs/DEVELOPER.md](docs/DEVELOPER.md)  
**Health + MCP URLs:** [docs/REFERENCE.md](docs/REFERENCE.md)

```
Agent / Cursor / Claude
        |  Bearer (local HS256 on a laptop)
        v
telecom-mcp :8080     POST /mcp/   /healthz  /readyz
        |
        v
telecom-middleware :9000     /api/v1    (or fake backend in dev)
        |
        v
MongoDB replica set  or  in-memory / fixtures
```

| Package | Role | Port |
|---------|------|------|
| `telecom-mcp/` | Tool gateway | 8080 |
| `telecom-middleware/` | Business API | 9000 |
| `telecom-mcp-client/` | CLI | — |
| `telecom-console/` | Ops UI | 5173 |

---

## Public portfolio demo

| | |
|--|--|
| Health | https://mcp.arshadify.online/healthz |
| Ready | https://mcp.arshadify.online/readyz |
| MCP | https://mcp.arshadify.online/mcp/ |

[Open the telecom agent tool lab](https://mcp.arshadify.online/) · [Plain-language docs and architecture diagrams](https://mcp.arshadify.online/docs).
Start a ten-minute synthetic customer session, run telecom scenarios, replay a write,
and run the 39-check evaluation scorecard across six quality dimensions. No real customer data or money is involved.
The MCP endpoint requires a bearer token; the page issues a limited demo identity.

The scorecard covers billing accuracy, service and order lookup, network incidents,
ticket creation, callbacks, refund handoff, account isolation, forged tokens, amount
ceilings, and duplicate suppression. It reports pass rate, eight-tool coverage,
latency, and expected/actual evidence. Live KPIs count tool outcomes and human
approval handoffs. A separate recorded Azure OpenAI agent run reports 11/12 exact tool plans,
10/10 argument checks and 2/2 multi-step journeys, with actual call evidence and limitations.
[Metric definitions and limitations](docs/EVALUATIONS.md).

This is the tool and control layer for agentic AI. An external MCP agent can connect
using [the Cursor template](mcp/cursor-mcp.staging.json); bring your own model.
The browser demonstrates deterministic tool execution, not LLM reasoning quality.

[Deployment and rollback](docs/DEPLOYMENT.md) · [Audit disposition](docs/AUDIT_REMEDIATION.md)
· [Database recovery plan](docs/BACKUP_RESTORE.md)

---

## Laptop (no Auth0, no Docker)

```powershell
.\scripts\dev.ps1 setup
.\scripts\dev.ps1 run-mcp          # leave running
.\scripts\dev.ps1 client-demo      # other terminal
```

Linux/macOS: `make setup` then `make run-mcp`. Token: `make token`. Fake demo customer: `CX-1234`.

Prerequisites: [uv](https://docs.astral.sh/uv/) ≥ 0.12.3, Python 3.11+.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

---

## Docker

```powershell
.\scripts\dev.ps1 demo
```

Middleware `http://127.0.0.1:9000/readyz`, MCP `http://127.0.0.1:8080/readyz`. Seeded `CX-2001`–`CX-2012`.

---

## Console

```powershell
.\scripts\dev.ps1 run-mcp
.\scripts\dev.ps1 run-middleware
.\scripts\dev.ps1 console-dev
```

http://127.0.0.1:5173 — Guide, health, audit, approvals, MCP JSON for Cursor.

---

## Quality

```bash
make check
```

Same as `.github/workflows/ci.yml`.

---

## Docs map

| File | Content |
|------|---------|
| [docs/AUDIENCE.md](docs/AUDIENCE.md) | Perito actors, end to end |
| [docs/DEVELOPER.md](docs/DEVELOPER.md) | DX path |
| [docs/REFERENCE.md](docs/REFERENCE.md) | Endpoints and tools |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Failures |
| [docs/AZURE_DEPLOY.md](docs/AZURE_DEPLOY.md) | Container Apps |
| [docs/decisions/](docs/decisions/) | ADRs |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Check / commits / branches |
| [mcp/README.md](mcp/README.md) | Agent config |

MIT. [LICENSE](LICENSE).
