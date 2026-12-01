# Deploy and verify

Both supported profiles use repository-built ACR images deployed by immutable digest.
Neither supports an `AUTH_DISABLED` switch.

## Public portfolio

[Open the demo](https://telecom-mcp-staging.calmfield-7654c7b3.uaenorth.azurecontainerapps.io/).
The resource retains its historical `staging` name but runs `TELECOM_MCP_ENV=demo`.
This is a synthetic sandbox, not staging connected to customer data. Its validator
requires the bundled fake backend, local verifier and memory store. Keep one replica.
Writes reset when it restarts. Never attach real data to this profile.

`POST /demo/session` issues a 10-minute token for fictional customer CX-1234. Missing
or invalid bearer tokens receive 401 at `/mcp/`. Demo tokens cannot approve refunds,
read another account, or read `/metrics` and `/kpi`. The public `/demo/kpis` endpoint
exposes only aggregate synthetic counters. The browser keeps its token in memory.

`.github/workflows/demo.yml` runs tests and cross-service integration, uploads an
evaluation report, builds `telecom-mcp/Dockerfile`, pushes a commit-labelled image,
deploys its digest, replaces configuration and probes the live revision. Failure
restores the previous ready revision. The summary records the source SHA and digest.

GitHub environment `demo` variables:

| Variables | Purpose |
|---|---|
| `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` | OIDC deploy identity |
| `REGISTRY_NAME`, `REGISTRY_SERVER` | Existing ACR |
| `RESOURCE_GROUP`, `APP_NAME`, `APPLICATION_URL` | Existing Container App |

Bootstrap an app with external HTTPS ingress on port 8080, multiple-revision mode,
an AcrPull runtime identity, and a random secret named `demo-signing-key`. Keep the
secret out of GitHub and committed files. A separate deploy identity needs AcrPush
on that registry and Container Apps Contributor on the portfolio resource group.
Federate the exact subject printed by `azure/login` with audience
`api://AzureADTokenExchange` and issuer `https://token.actions.githubusercontent.com`.
This repository uses the immutable-ID subject
`repo:arshad98333@198939195/telecom-ai-gateway@1352782974:environment:demo`.
Do not substitute the older name-only format; Azure compares the subject exactly.

```sh
gh workflow run demo.yml --ref development
python scripts/verify_deployment.py https://<portfolio-fqdn> --demo
```

`demo-monitor.yml` runs external probes hourly. Enable GitHub Actions failure
notifications for this repository. It checks healthy readiness, missing and forged
credentials, authenticated billing and the telecom scorecard.

## Shared staging and production

Root workflows `cd-staging.yml` and `cd-production.yml` form one ACR promotion path.
Staging builds both services, deploys `telecom-mcp/infra/azure/main.bicep`, and creates
`staged-<commit>` tags only after verification. Production resolves those tags to
digests, verifies the commit belongs to its branch and deploys the same images with
the matching IaC checkout. Protect the production environment with required reviewers.

In addition to OIDC and registry variables above, configure:

| Variables | Requirement |
|---|---|
| `REGISTRY_RESOURCE_ID`, `RESOURCE_GROUP`, `KEY_VAULT_NAME` | Existing ACR (may be shared across resource groups); RBAC vault in the deployment group |
| `JWKS_URL`, `JWT_ISSUER`, `JWT_AUDIENCE`, `CLAIM_NAMESPACE` | Real identity provider; namespace ends in `/` |
| `SERVICE_TOKEN_URL`, `SERVICE_CLIENT_ID` | Gateway service's client credentials identity |
| `BACKEND_BASE_URL` | Optional existing middleware; integrated deployment uses the private middleware output |
| `APPLICATION_INSIGHTS_ID`, `ACTION_GROUP_ID`, `APPLICATION_URL` | Production telemetry, action group with real receivers, gateway URL |

Provision these Key Vault secret names out of band:

- `telecom-mcp-service-client-secret`
- `telecom-mcp-redis-url` (TLS-enabled shared Redis)
- `telecom-mcp-backend-api-key` (legacy backend credential reference)
- `telecom-mcp-appinsights-connection-string`
- `telecom-middleware-mongodb-uri` (Atlas dedicated replica set with continuous backup)

`main.bicep` provisions the environment, managed identity, RBAC and gateway. With
`middlewareImage` supplied it invokes `middleware.bicep` for a private middleware.
Both caller JWT and an allowlisted service identity are required. Neither staging
nor production accepts memory storage, local identity or unchecked service auth.
Schema/index reconciliation runs at startup; this release has no destructive data
migration. Follow [BACKUP_RESTORE.md](BACKUP_RESTORE.md) before using real data.

Production deploys `alerts.bicep` and `uptime.bicep` against the supplied App Insights
resource and action group. The portfolio uses GitHub probes; it does not imply that
a production Azure notification channel or database has already been provisioned.

## Rollback

Applications use multiple revisions and keep a warm replica. Probes parse readiness
JSON and require `status == healthy`; a 200 with `degraded` fails. For an integrated
release, verify and roll back **both** services if required:

```sh
az containerapp revision activate -g <group> -n <app> --revision <previous-ready-revision>
az containerapp ingress traffic set -g <group> -n <app> --revision-weight <previous-ready-revision>=100
python scripts/verify_deployment.py https://<gateway-fqdn>
```

Use `--demo` for the portfolio. A legacy unauthenticated revision fails this probe;
restoring availability to it is not a completed security remediation. Keep the previous
images and revisions until the release has been verified.

## Portfolio custom domain

The public demo is served at `https://mcp.arshadify.online`, with documentation at
`/docs` and streamable MCP HTTP at `/mcp/`. The original Container Apps hostname
remains usable. Hostinger DNS contains only these additional records:

- `mcp` CNAME → `telecom-mcp-staging.calmfield-7654c7b3.uaenorth.azurecontainerapps.io`
- `asuid.mcp` TXT → the app's `properties.customDomainVerificationId` from Azure

Both use a 300-second TTL. Azure Container Apps manages the certificate. Keep the
CNAME pointed directly at the app for managed-certificate validation and renewal.
The binding belongs to the app ingress, so image revision changes preserve it.
Use the custom origin for the GitHub `demo` environment's `APPLICATION_URL` so
post-deployment and scheduled probes exercise DNS, TLS and application behavior.

Recreate only if moving to a new app/environment:

```sh
az containerapp hostname add -n telecom-mcp-staging -g rg-telecom-staging \
  --hostname mcp.arshadify.online
az containerapp hostname bind -n telecom-mcp-staging -g rg-telecom-staging \
  --hostname mcp.arshadify.online --environment telecom-mcp-staging-env \
  --validation-method CNAME
```

Verify certificate issuance/binding before switching probes. Never delete unrelated
DNS records or change apex, email or other subdomain records for this deployment.
