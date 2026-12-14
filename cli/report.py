"""Rupee Radar CLI — print the same report the dashboard shows.

Usage:
    python -m cli.report data/sample-billing-oct-nov-2026.csv
    python -m cli.report path/to/your-cur-export.csv [--json]

No AWS credentials needed: the input is a CUR-format CSV file.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.analyzer import analyze_csv_text, plain_english_summary  # noqa: E402


def format_report(report, path: Path) -> str:
    lines = [
        "",
        "  ₹  RUPEE RADAR — your cloud bill, in plain English",
        f"  File: {path}",
        "  " + "-" * 60,
    ]
    for sentence in plain_english_summary(report):
        lines.append(f"  • {sentence}")
    lines.append("")
    lines.append("  Top services by spend:")
    for service in report.by_service:
        lines.append(
            f"    {service['service']:<15} ₹{service['cost_inr']:>12,.2f}"
            f"  (${service['cost_usd']:>9,.2f})  {service['share_pct']:>5}%"
        )
    lines.append("")
    lines.append("  Spend by month:")
    for month in report.by_month:
        lines.append(
            f"    {month['month']}   ₹{month['cost_inr']:>12,.2f}"
            f"  (${month['cost_usd']:>9,.2f})"
        )
    lines.append("")
    if report.waste_flags:
        lines.append("  Waste flags — check these first:")
        for flag in report.waste_flags:
            lines.append(
                f"    [{flag.confidence}] {flag.title} — {flag.resource_id}"
                f" ({flag.month}): ₹{flag.monthly_cost_inr:,.2f}/month"
            )
            lines.append(f"            {flag.detail}")
        lines.append(
            f"    Estimated savings if all fixed: "
            f"₹{report.estimated_savings_inr:,.2f}/month"
            f" (${report.estimated_savings_usd:,.2f})"
        )
    else:
        lines.append("  No waste flags found in this billing data.")
    lines.append("")
    lines.append(
        "  Note: flags are billing-data heuristics. Confirm in the AWS"
        " console before deleting anything. USD converted at a fixed"
        " demo rate of 83.50 INR/USD."
    )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Rupee Radar — explain a CUR billing CSV in plain English."
    )
    parser.add_argument("csv_file", type=Path, help="CUR-format CSV export")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = parser.parse_args(argv)

    if not args.csv_file.exists():
        print(f"error: file not found: {args.csv_file}", file=sys.stderr)
        return 2
    text = args.csv_file.read_text(encoding="utf-8")
    report = analyze_csv_text(text)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_report(report, args.csv_file))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
