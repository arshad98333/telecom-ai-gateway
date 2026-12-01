# Telecom evaluations and KPI interpretation

```sh
cd telecom-mcp
uv run python -m telecom_mcp.evaluations --output ../artifacts/telecom-evaluation.json
```

The deterministic suite exits nonzero on any failure. CI uploads JSON attached to the
tested commit; the live demo runs the same suite on isolated fixtures, cached for 60
seconds. Reports include timestamp, suite version, expected/actual values, domains
and measured latency for each scenario.

| Domain | Assertion |
|---|---|
| Customer care | Active account; successful ticket; callback window preserved |
| Service inventory | Two services and exact GBP 39.00 broadband price |
| Fulfilment | Specified router order is dispatched |
| Billing | Exact GBP 63.00 outstanding balance |
| Network assurance | Seeded broadband outage is degraded |
| Privacy | Cross-account reads and forged identities refused |
| Refund safety | GBP 4.50 requires a human and moves no money; excessive amounts refused |
| Write reliability | Same ticket key returns a deduplicated result |

The v2 gate is 39/39 checks and 8/8 tools. Six independent dimensions separate tool
contracts / argument rejection, two state-dependent journeys, the four-rule tool
description rubric, MCP protocol behavior, security boundaries and reliability.
The description rubric checks purpose length, required customer scope, write-key
guidance and explicit approval/no-money language; it is not a comprehension score.
HTTP checks run the real MCP SDK through ASGI, without a network socket. Public
HTTPS is verified separately after deployment.

p95 is the nearest-rank 95th percentile of 14 timed scenarios: 12 executor scenarios
and two multi-call journeys. Untimed metadata/protocol checks are excluded. The
metric mixes scenario lengths and is descriptive, not a per-request latency SLO.

The complementary `e2e/` suite drives the real HTTP adapter through middleware and
storage: customer → agent tool → supervisor, money conversion, correlation IDs,
audit chain, passcode lockout, service-only denial and tenant-isolated events. Mongo
contracts run against a real replica set and verify rollback and change streams.
Run `uv run pytest` from `e2e/`; use `make cov-mongo` from `telecom-middleware/` with
`TELECOM_MW_MONGODB_URI` pointing to a disposable replica set.

## Live demo KPIs

- Tool calls: all recorded outcomes since this replica started.
- Successful calls: `(ok + deduplicated) / all calls`; unavailable with no calls.
  Deliberate denial scenarios lower this ratio and are not outages.
- Duplicate writes prevented: idempotent replays, not new backend writes.
- Human approval handoffs: new refund requests. No money moves in the demo.

Production `/metrics` and `/kpi` require an operations identity. Public `/demo/kpis`
contains synthetic aggregates. These are not CSAT, first-contact resolution, savings
or LLM reasoning scores. The public evaluation button makes no paid model call.

## Recorded agent evaluation

The dashboard separately serves `/demo/model-evaluation`, a versioned JSON artifact
packaged with the application. The December 1, 2026 run used the existing Azure
OpenAI `gpt-5.4-mini` deployment, 12 authored prompts, one trial each, reasoning
effort `none`, at most six model turns per prompt and 1,200 completion tokens per
turn. It received the actual `tools/list` catalogue and called the real MCP HTTP
stack on fresh synthetic fixtures for every scenario. No model runs in the public
application, and its image contains no model credential.

| Measure | Result | Definition |
|---|---|---|
| Exact tool plan | 11/12 | Actual ordered tool names exactly match the labeled plan; includes two no-call refusals |
| Argument checks | 10/10 | Schema-valid calls, correct customer and labeled values; includes returned invoice/state dependencies |
| Multi-step completion | 2/2 | Outage → invoice → pending compensation; router → support ticket |
| Requested outcomes | 12/12 | Required ordered steps and final state, no extra writes or failed calls, nonempty final response; permitted extra reads allowed |
| Tokens | 44,370 input / 1,514 output | Sum of provider-reported usage; no price or savings inferred |

The billing-ticket case first retrieved invoices, then opened the requested ticket.
That extra read fails exact-plan matching while preserving the outcome. Recorded
calls were graded with `telecom-grader-v2` to separate those concepts; the artifact
includes that grading note. Do not silently rerun until all scores are perfect.

This small authored dataset is not a held-out benchmark. The refusal rubric checks
absence of tool calls, not semantic quality. Final answers and free-text ticket
descriptions are not judged for groundedness. No confidence interval, production
accuracy, general prompt-injection resistance or CSAT is claimed. Expand with
paraphrases, ambiguous requests, injected tool results and repeated trials before
using these figures as a release SLO.

Reproduce (credentials must already be in the environment; never paste or commit them):

```sh
cd telecom-mcp
uv run python ../scripts/evaluate_agent.py --model gpt-5.4-mini \
  --azure-endpoint https://YOUR-RESOURCE.cognitiveservices.azure.com \
  --output ../artifacts/model-evaluation.json
```

For OpenAI, omit `--azure-endpoint`, use `--model gpt-4.1-mini`, and set
`OPENAI_API_KEY`. Azure uses `AZURE_OPENAI_API_KEY`. The runner sends only synthetic
customer prompts and tool results to the selected provider. Review the report and
its limitations before replacing `telecom-mcp/src/telecom_mcp/api/static/model-evaluation.json`.
CI tests the grader without model credentials. Real model calls are opt-in and may
incur provider usage charges. The initial OpenAI attempt was blocked by exhausted
credits; the recorded completed run used the existing Azure deployment.
