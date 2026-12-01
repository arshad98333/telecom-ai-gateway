# Azure deployment

The canonical, executable deployment and rollback guide is [DEPLOYMENT.md](DEPLOYMENT.md).

The public portfolio runs the synthetic-only `demo` profile. Every MCP call requires a short-lived demo customer bearer token. Shared staging and production require JWKS authentication; there is no authentication-disable setting.
