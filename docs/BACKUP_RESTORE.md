# MongoDB durability and restore drill

The production store is a **MongoDB Atlas dedicated replica set with continuous
cloud backup and point-in-time recovery enabled**. Transactions and change streams
are required. A free cluster, standalone mongod or Docker volume alone does not meet
this requirement. The portfolio demo does not create a paid cluster.

Store its TLS URI in Key Vault as `telecom-middleware-mongodb-uri`. Use separate users
and databases for staging and production, with network access limited to the app.
Record retention, backup region/encryption and restore permissions before real data
is used. Initial targets: RPO ≤ 5 minutes, RTO ≤ 60 minutes. These are targets, not
measured guarantees.

## Quarterly drill and before destructive migrations

1. Record the source cluster, latest backup and a recovery timestamp. Record counts
   and sample IDs for tickets, approvals, idempotency keys, audit and outbox.
2. Restore that time to a **new isolated cluster** through Atlas PITR. Never overwrite
   the source or connect the restored outbox to production consumers.
3. Run `telecom-middleware check-store` using the frozen production image against
   the restored URI; verify replica-set health, schema validators and indexes.
4. Check the recorded samples and audit hash chain. Replay a completed idempotency
   key and prove no new ticket is created. Verify expired approvals are refused.
5. Run Mongo contract tests in a separate disposable database. The suite deletes its
   own `telecom_contract_*` and `telecom_adapter_*` databases; use a test-only identity.
6. Measure actual RPO/RTO, record evidence and remediation owners, then retire the
   temporary restore through the provider's normal approval process.

Actual recovery additionally requires pausing writers and consumers, changing the
vault URI, deploying a new revision, checking records/replays and then resuming
consumers. Keep the source intact until reconciliation is complete.

Compose uses a loopback-only Mongo port and a development volume. Generate secrets
with `python scripts/local_env.py --compose-only` before starting it. This is not the
production backup plan.
