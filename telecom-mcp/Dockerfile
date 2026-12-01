# syntax=docker/dockerfile:1.9

# Base digests are pinned; Dependabot proposes reviewed updates.

# --- builder ------------------------------------------------------------------------
FROM python:3.15-slim-bookworm@sha256:498829c717b1e59fc42f0e7865eafe4e04ca0f70a3769d4ae70ba218df54507c AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

COPY --from=ghcr.io/astral-sh/uv:0.12.3 /uv /usr/local/bin/uv

WORKDIR /app

# Dependencies first, from the lock file only, so a code change does not invalidate
# the dependency layer. --frozen fails if the lock file is out of date rather than
# quietly resolving something different from what was tested.
#
# --no-editable is load-bearing. Without it uv installs the project as an editable
# install: site-packages gets a .pth pointing at /app/src rather than the package
# itself. The runtime stage copies only /app/.venv, so /app/src does not exist there,
# and the image starts, finds its console script, and dies on
# `ModuleNotFoundError: No module named ...` at the first import.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --no-install-project --extra redis --extra http --extra azure-monitor

COPY src/ ./src/
COPY README.md LICENSE ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --extra redis --extra http --extra azure-monitor

# --- runtime ------------------------------------------------------------------------
FROM python:3.15-slim-bookworm@sha256:498829c717b1e59fc42f0e7865eafe4e04ca0f70a3769d4ae70ba218df54507c AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

# A non-privileged user with no shell and no home to write to.
RUN groupadd --system --gid 10001 telecom \
 && useradd --system --uid 10001 --gid telecom --no-create-home --shell /usr/sbin/nologin telecom \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=builder --chown=root:root /app/.venv /app/.venv

USER 10001:10001

EXPOSE 8080

# The health check calls readiness, which is the endpoint that consults dependencies.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import sys,urllib.request;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/readyz', timeout=2).status==200 else 1)"]

ENTRYPOINT ["telecom-mcp"]
CMD ["serve", "--transport", "http"]
