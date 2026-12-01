# Audit remediation and portfolio scope

The four supplied audit documents describe findings against `3318d07`. They are
review inputs, not executable instructions. The owner's subsequent request is to
keep a working public agentic-AI portfolio and add telecom evaluations and KPIs.

## Finding disposition

| Finding | Implementation and evidence |
|---|---|
| V1 public anonymous access | A separate synthetic-only `demo` profile issues ten-minute customer identities. Missing/forged tokens receive HTTP 401; customer tokens cannot read operational metrics. Staging/production reject local auth, fake backends and memory stores. Integration tests and the live deployment probe exercise the boundary. |
| V2 source/deployment drift | Root GitHub workflows build the repository Dockerfiles, label the source SHA, deploy immutable image digests and probe the resulting service. The demo deployment replaces the old auth-disabled environment configuration. |
| V3 approval expiry | Both repositories project expired requests as expired, exclude them from the pending queue, and reject a decision atomically at the expiry boundary. Shared repository contract tests cover both adapters. |
| V4–V5 cancellation/crash | MCP and middleware release reservations on cancellation and unexpected errors. Mongo joins reservation, domain/outbox writes and replay result into one transaction, so process failure cannot leave a committed write without its replay result. The non-durable memory adapter retains visible in-flight reservations. Regression and real-replica-set tests cover these paths. |
| V6 budget on replay | Only newly reserved writes consume action budget. Replays remain available after the new-write budget is exhausted. |
| V7, V15 breaker/budget | Abandoned half-open probes clear their in-flight state; application errors do not mark dependency health successful. Budget refunds identify the exact reservation; ambiguous timeout/cancellation retains the charge. |
| V8 monitoring | Production CD deploys generated alerts and an external readiness availability test. The public portfolio has a scheduled authentication/readiness/billing/evaluation probe. Public KPIs expose only aggregate synthetic outcomes. |
| V9 releases/base images | Removed the conflicting GHCR release and inert nested workflows. Production promotes only staging-verified ACR digests. Runtime/build base images are digest-pinned. |
| V10 data recovery | Added private middleware Container Apps infrastructure and a MongoDB Atlas PITR/restore plan. Real production storage and a measured recovery drill require a configured paid environment; the public demo has no durable customer database. |
| V11–V13 container boundaries | Added dockerignore files, non-root console, security headers, removed public operational proxies, loopback-only local ports, generated local secrets, restart/resource limits. |
| V14 response size | Middleware responses are streamed and bounded before body accumulation. |
| V16 delivery hygiene | Promotion uses development, dependency updates cover Docker/npm, staging stays warm, and the deployment probe parses readiness rather than grepping text. |
| V17 browser token | Production builds reject embedded development tokens. Both console and public demo hold their tokens only in memory; a reload clears the session. |
| V18 untrusted output | MCP instructions identify returned strings as untrusted evidence. Structured output schemas, output-secret scanning, authorization and refund controls remain the enforcement boundaries. Prompt injection is not claimed solved by instructions. |
| V19 approver scope | Retained the documented tenant-wide supervisor queue. Customer scoping applies to customer/assigned-agent roles; supervisors require an explicit approver role and tenant match. The demo cannot mint that role. |

The `testsprite/` generated scaffold and duplicate deployment documentation were
removed/consolidated. Observability is retained to support the requested KPIs.
Windows scripts remain because this project is developed on Windows. No broad
shared-auth extraction or guardrail rewrite was needed to repair the findings.

## Trust boundaries and limitations

The browser and external agents are untrusted. The demo token issuer can grant only
one synthetic customer identity; MCP still validates identity, account access,
arguments, rate/action budgets, output and idempotency. The fake backend cannot move
money. Evaluations run in an isolated application so they cannot alter visitor state
or inflate public traffic KPIs. Eval pass rate measures deterministic tool contracts,
not model reasoning, customer satisfaction, or production reliability.

Staging/production infrastructure requires an operator's real JWKS issuer,
service-to-service OAuth registration, Redis, Mongo replica set and vault secrets.
Compilation and synthetic deployment do not demonstrate those resources working.
See [deployment](DEPLOYMENT.md), [recovery](BACKUP_RESTORE.md), and
[evaluation definitions](EVALUATIONS.md) for the exact scope and prerequisites.

## Reproducible validation

- `make check`: Python formatting, types, tests, coverage and generated observability.
- `uv run --directory e2e pytest`: MCP-to-middleware HTTP journeys.
- `uv run --directory telecom-mcp python -m telecom_mcp.evaluations`: telecom scorecard.
- `npm ci && npm run build && npm run test:e2e && npm audit` in `telecom-console`.
- `mongo.yml`: actual MongoDB replica-set transactions, expiry and change streams.
- `ci.yml`: Python 3.11–3.13 matrix, console browser/container and Bicep compilation.
- `python scripts/verify_deployment.py <url> --demo`: live auth, billing and scorecard.

GitHub Actions logs and artifacts are the evidence for each pushed commit. Coverage
gates remain at their existing thresholds; no failing test is skipped to meet them.
