"""Rupee Radar — plain-English cloud-cost watchdog.

Reads AWS Cost and Usage Report (CUR) format CSV billing exports and
produces: top services by spend, month-over-month change, waste flags
detectable from billing data alone, and an estimated-savings figure.

No live AWS API calls are made anywhere in this project. All money is
shown INR-first; USD figures in the CUR are converted at a fixed,
clearly labelled demo rate (see INR_PER_USD).
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import dataclass, field

# Fixed demo conversion rate, labelled wherever it is shown.
# Real bills should use the rate on the invoice date.
INR_PER_USD = 83.50

# CUR columns we actually read. Anything else in the file is ignored,
# so exports with extra columns still work.
COL_DATE = "lineItem/UsageStartDate"
COL_PRODUCT = "lineItem/ProductCode"
COL_USAGE_TYPE = "lineItem/UsageType"
COL_COST = "lineItem/UnblendedCost"
COL_RESOURCE = "lineItem/ResourceId"
COL_TAG_ATTACHED = "resourceTags/user:Attached"


@dataclass
class WasteFlag:
    rule: str
    title: str
    detail: str
    resource_id: str
    month: str
    monthly_cost_usd: float
    confidence: str  # "high" | "medium" — billing data alone cannot prove waste

    @property
    def monthly_cost_inr(self) -> float:
        return round(self.monthly_cost_usd * INR_PER_USD, 2)

    @property
    def savings_usd(self) -> float:
        return self.monthly_cost_usd


@dataclass
class Report:
    months: list[str] = field(default_factory=list)
    total_usd: float = 0.0
    total_inr: float = 0.0
    by_service: list[dict] = field(default_factory=list)
    by_month: list[dict] = field(default_factory=list)
    mom_change_pct: float | None = None
    mom_change_usd: float | None = None
    waste_flags: list[WasteFlag] = field(default_factory=list)
    estimated_savings_usd: float = 0.0
    estimated_savings_inr: float = 0.0
    rows_parsed: int = 0
    rows_skipped: int = 0
    unknown_attachment_volumes: int = 0

    def to_dict(self) -> dict:
        return {
            "months": self.months,
            "total_usd": round(self.total_usd, 2),
            "total_inr": round(self.total_inr, 2),
            "currency_note": f"USD converted at fixed demo rate {INR_PER_USD} INR/USD",
            "by_service": self.by_service,
            "by_month": self.by_month,
            "mom_change_pct": self.mom_change_pct,
            "mom_change_usd": self.mom_change_usd,
            "waste_flags": [
                {
                    "rule": f.rule,
                    "title": f.title,
                    "detail": f.detail,
                    "resource_id": f.resource_id,
                    "month": f.month,
                    "monthly_cost_usd": round(f.monthly_cost_usd, 2),
                    "monthly_cost_inr": f.monthly_cost_inr,
                    "confidence": f.confidence,
                }
                for f in self.waste_flags
            ],
            "estimated_savings_usd": round(self.estimated_savings_usd, 2),
            "estimated_savings_inr": round(self.estimated_savings_inr, 2),
            "rows_parsed": self.rows_parsed,
            "rows_skipped": self.rows_skipped,
            "unknown_attachment_volumes": self.unknown_attachment_volumes,
        }


def _month_of(date_value: str) -> str:
    """'2026-11-04T00:00:00Z' -> '2026-11'. Returns '' if unparseable."""
    value = (date_value or "").strip()
    if len(value) >= 7 and value[4] == "-":
        return value[:7]
    return ""


def _to_float(value: str) -> float | None:
    try:
        return float((value or "").strip())
    except (TypeError, ValueError):
        return None


def parse_cur_csv(text: str) -> tuple[list[dict], int]:
    """Parse CUR-format CSV text into normalised rows.

    Returns (rows, skipped_count). A row is skipped only when its date
    or its cost cannot be read; rows with zero cost are kept.
    """
    reader = csv.DictReader(io.StringIO(text))
    rows: list[dict] = []
    skipped = 0
    for raw in reader:
        month = _month_of(raw.get(COL_DATE, ""))
        cost = _to_float(raw.get(COL_COST, ""))
        if not month or cost is None:
            skipped += 1
            continue
        rows.append(
            {
                "month": month,
                "product": (raw.get(COL_PRODUCT) or "Unknown").strip() or "Unknown",
                "usage_type": (raw.get(COL_USAGE_TYPE) or "").strip(),
                "cost_usd": cost,
                "resource_id": (raw.get(COL_RESOURCE) or "").strip(),
                "attached_tag": (raw.get(COL_TAG_ATTACHED) or "").strip().lower(),
            }
        )
    return rows, skipped


def _is_idle_eip(usage_type: str) -> bool:
    return "idleaddress" in usage_type.lower()


def _is_snapshot(usage_type: str) -> bool:
    return "snapshotusage" in usage_type.lower()


def _is_volume(usage_type: str) -> bool:
    return "ebs:volumeusage" in usage_type.lower()


def _is_lb_hours(usage_type: str) -> bool:
    lowered = usage_type.lower()
    return "loadbalancer" in lowered and ("usage" in lowered or "hours" in lowered)


def _is_lb_traffic(usage_type: str) -> bool:
    lowered = usage_type.lower()
    return "loadbalancer" in lowered and any(
        token in lowered for token in ("data-processing", "dataprocessing", "lcu", "bytes")
    )


def detect_waste(rows: list[dict]) -> tuple[list[WasteFlag], int]:
    """Waste flags detectable from billing data alone.

    Every rule is a heuristic, and the confidence field says so:
    billing data shows spend, not intent. A snapshot line, for example,
    proves snapshot storage exists — not that the snapshot is safe to
    delete. The dashboard shows these as "check this", never as fact.
    """
    flags: list[WasteFlag] = []
    unknown_attachment = 0

    # Aggregate cost per (rule-key, resource, month).
    eip: dict[tuple[str, str], float] = defaultdict(float)
    snap: dict[tuple[str, str], float] = defaultdict(float)
    vol: dict[tuple[str, str], float] = defaultdict(float)
    vol_attached: dict[tuple[str, str], str] = {}
    lb_hours: dict[tuple[str, str], float] = defaultdict(float)
    lb_traffic_resources: set[tuple[str, str]] = set()

    for row in rows:
        key = (row["resource_id"], row["month"])
        usage = row["usage_type"]
        cost = row["cost_usd"]
        if _is_idle_eip(usage) and cost > 0:
            eip[key] += cost
        elif _is_snapshot(usage) and cost > 0:
            snap[key] += cost
        elif _is_volume(usage) and cost > 0:
            vol[key] += cost
            # The Attached tag is only present when the account owner
            # enables resource tagging on the export. No tag = unknown,
            # and unknown is never flagged as waste.
            tag = row["attached_tag"]
            if tag in ("true", "false"):
                vol_attached[key] = tag
        if _is_lb_hours(usage) and cost > 0:
            lb_hours[key] += cost
        if _is_lb_traffic(usage):
            lb_traffic_resources.add(key)

    for (resource, month), cost in sorted(eip.items()):
        flags.append(WasteFlag(
            rule="idle_elastic_ip",
            title="Idle Elastic IP address",
            detail=(
                "This Elastic IP is allocated but attached to nothing, "
                "so AWS charges for it every hour. Release it (or attach "
                "it to a running instance) and the charge stops."
            ),
            resource_id=resource or "unknown",
            month=month,
            monthly_cost_usd=round(cost, 2),
            confidence="high",
        ))

    for (resource, month), cost in sorted(snap.items()):
        flags.append(WasteFlag(
            rule="ebs_snapshot_spend",
            title="EBS snapshot storage — review",
            detail=(
                "Snapshot storage is billed every month. Old snapshots "
                "are the classic forgotten cost. Check the snapshot's age "
                "and retention need in the console before deleting — "
                "billing data alone cannot tell you if it is still needed."
            ),
            resource_id=resource or "unknown",
            month=month,
            monthly_cost_usd=round(cost, 2),
            confidence="medium",
        ))

    for (resource, month), cost in sorted(vol.items()):
        tag = vol_attached.get((resource, month), "")
        if tag == "false":
            flags.append(WasteFlag(
                rule="unattached_ebs_volume",
                title="EBS volume with no attached instance",
                detail=(
                    "This volume is tagged as unattached, yet it is still "
                    "billed every month. Snapshot anything worth keeping, "
                    "then delete the volume."
                ),
                resource_id=resource or "unknown",
                month=month,
                monthly_cost_usd=round(cost, 2),
                confidence="high",
            ))
        elif tag == "":
            unknown_attachment += 1

    for (resource, month), cost in sorted(lb_hours.items()):
        if (resource, month) not in lb_traffic_resources and resource:
            flags.append(WasteFlag(
                rule="idle_load_balancer",
                title="Load balancer with hours but no traffic",
                detail=(
                    "This load balancer billed for hours in this month but "
                    "recorded no data-processing/LCU usage, which suggests "
                    "nothing is routing through it. Check whether it still "
                    "serves traffic before removing it."
                ),
                resource_id=resource,
                month=month,
                monthly_cost_usd=round(cost, 2),
                confidence="medium",
            ))

    return flags, unknown_attachment


def build_report(rows: list[dict], skipped: int = 0) -> Report:
    """Build the full report from parsed CUR rows."""
    report = Report(rows_parsed=len(rows), rows_skipped=skipped)
    if not rows:
        return report

    by_service: dict[str, float] = defaultdict(float)
    by_month: dict[str, float] = defaultdict(float)
    for row in rows:
        by_service[row["product"]] += row["cost_usd"]
        by_month[row["month"]] += row["cost_usd"]

    report.total_usd = sum(by_month.values())
    report.total_inr = round(report.total_usd * INR_PER_USD, 2)
    report.months = sorted(by_month)
    report.by_service = [
        {
            "service": name,
            "cost_usd": round(cost, 2),
            "cost_inr": round(cost * INR_PER_USD, 2),
            "share_pct": round(cost / report.total_usd * 100, 1) if report.total_usd else 0.0,
        }
        for name, cost in sorted(by_service.items(), key=lambda item: -item[1])
    ]
    report.by_month = [
        {
            "month": month,
            "cost_usd": round(by_month[month], 2),
            "cost_inr": round(by_month[month] * INR_PER_USD, 2),
        }
        for month in report.months
    ]

    if len(report.months) >= 2:
        latest, previous = report.months[-1], report.months[-2]
        report.mom_change_usd = round(by_month[latest] - by_month[previous], 2)
        if by_month[previous]:
            report.mom_change_pct = round(
                (by_month[latest] - by_month[previous]) / by_month[previous] * 100, 1
            )

    flags, unknown = detect_waste(rows)
    report.waste_flags = flags
    report.unknown_attachment_volumes = unknown
    # "Estimated savings per month" must mean one month's run-rate, so
    # it sums only the flags from the latest month — not every month in
    # the file added together.
    latest_month = report.months[-1] if report.months else ""
    report.estimated_savings_usd = round(
        sum(f.savings_usd for f in flags if f.month == latest_month), 2
    )
    report.estimated_savings_inr = round(report.estimated_savings_usd * INR_PER_USD, 2)
    return report


def analyze_csv_text(text: str) -> Report:
    rows, skipped = parse_cur_csv(text)
    return build_report(rows, skipped)


def plain_english_summary(report: Report) -> list[str]:
    """One-line-per-finding summary, written for a beginner."""
    lines: list[str] = []
    if not report.rows_parsed:
        return ["No billing rows could be read from this file. Check it is a CUR-format CSV."]
    lines.append(
        f"Total spend across {len(report.months)} month(s): "
        f"₹{report.total_inr:,.2f} (${report.total_usd:,.2f})."
    )
    if report.by_service:
        top = report.by_service[0]
        lines.append(
            f"Biggest cost is {top['service']}: ₹{top['cost_inr']:,.2f} "
            f"({top['share_pct']}% of the bill)."
        )
    if report.mom_change_pct is not None:
        direction = "up" if report.mom_change_pct >= 0 else "down"
        lines.append(
            f"Month over month, spend is {direction} {abs(report.mom_change_pct)}% "
            f"({report.months[-2]} → {report.months[-1]})."
        )
    if report.waste_flags:
        lines.append(
            f"Found {len(report.waste_flags)} waste flag(s). Fixing all of them could "
            f"save about ₹{report.estimated_savings_inr:,.2f} per month "
            f"(${report.estimated_savings_usd:,.2f})."
        )
    else:
        lines.append("No waste flags found in this billing data.")
    if report.unknown_attachment_volumes:
        lines.append(
            f"{report.unknown_attachment_volumes} EBS volume(s) have no attachment "
            "tag in this export, so they could not be checked — enable resource "
            "tagging on the CUR export to check them."
        )
    return lines
