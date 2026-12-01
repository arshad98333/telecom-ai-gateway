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

The gate is 12/12 assertions and 8/8 tools. p95 is the nearest-rank 95th percentile of
12 measured scenario durations, including both calls for the replay scenario. It is
descriptive, not a production latency SLO.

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
or LLM reasoning scores. No model judge or paid model call is used. Model evaluation
would additionally need a versioned model/prompt, held-out utterances, expected tool
plans, grounded-answer rubrics, and cost/token measurements.
