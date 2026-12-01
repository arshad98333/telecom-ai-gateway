import argparse
import asyncio
import json
from pathlib import Path

from telecom_mcp.evaluations.runner import evaluate


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate synthetic telecom tool scenarios")
    parser.add_argument("--output", type=Path, default=Path("evaluation-report.json"))
    args = parser.parse_args()
    report = asyncio.run(evaluate())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{report['passed']}/{report['total']} scenarios passed; report: {args.output}")  # noqa: T201
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
