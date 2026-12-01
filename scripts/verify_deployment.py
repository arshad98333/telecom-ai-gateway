"""Readiness plus negative authentication probes for a deployed gateway."""
from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request


def request(url: str, payload: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    headers = {"Accept": "application/json, text/event-stream"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, {}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    url = args.url.rstrip("/")
    for attempt in range(30):
        try:
            status, body = request(f"{url}/readyz")
            if status == 200 and body.get("status") == "healthy":
                break
        except (OSError, ValueError):
            pass
        time.sleep(5)
    else:
        raise SystemExit("Deployment never became healthy")
    for credential in [None, "x.y.z"]:
        status, _ = request(f"{url}/mcp/", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, credential)
        if status != 401:
            raise SystemExit(f"Authentication probe failed: tools/list returned {status}")
        if request(f"{url}/metrics", token=credential)[0] != 401:
            raise SystemExit("Operational metrics were exposed without authentication")
    if args.demo:
        status, session = request(f"{url}/demo/session", {})
        if status != 200:
            raise SystemExit("Demo session failed")
        token = session["access_token"]
        status, body = request(f"{url}/mcp/", {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "get_invoice_summary", "arguments": {"cx_id": "CX-1234"}}}, token)
        result = body.get("result", {})
        if (status != 200 or body.get("error") or result.get("isError")
                or result.get("structuredContent", {}).get("total_outstanding") != "63.00"):
            raise SystemExit("Authenticated demo billing workflow failed")
        status, report = request(f"{url}/demo/evaluations", {})
        if status != 200 or report.get("passed") != report.get("total") or not report.get("total"):
            raise SystemExit("Demo telecom evaluation failed")
        print(f"Telecom evaluations: {report['passed']}/{report['total']} passed")
    print("Verified: healthy readiness; missing and invalid credentials refused; metrics protected")


if __name__ == "__main__":
    main()
