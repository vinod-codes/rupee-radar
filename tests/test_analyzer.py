"""Tests for the Rupee Radar analyzer (pure logic, no server needed)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.analyzer import analyze_csv_text, build_report, parse_cur_csv  # noqa: E402

HEADER = (
    "lineItem/UsageStartDate,lineItem/ProductCode,lineItem/UsageType,"
    "lineItem/UnblendedCost,lineItem/ResourceId,resourceTags/user:Attached\n"
)


def _csv(body: str) -> str:
    return HEADER + body


def test_top_service_and_total():
    text = _csv(
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-BoxUsage:t3.large,100.00,i-1,\n"
        "2026-11-02T00:00:00Z,AmazonS3,APS1-TimedStorage-ByteHrs,25.00,,\n"
        "2026-11-03T00:00:00Z,AmazonEC2,APS1-BoxUsage:t3.large,50.00,i-1,\n"
    )
    report = analyze_csv_text(text)
    assert report.total_usd == 175.00
    assert report.by_service[0]["service"] == "AmazonEC2"
    assert report.by_service[0]["cost_usd"] == 150.00
    assert report.by_service[0]["share_pct"] == 85.7


def test_month_over_month_change():
    text = _csv(
        "2026-10-01T00:00:00Z,AmazonEC2,APS1-BoxUsage:t3.large,100.00,i-1,\n"
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-BoxUsage:t3.large,125.00,i-1,\n"
    )
    report = analyze_csv_text(text)
    assert report.mom_change_pct == 25.0
    assert report.mom_change_usd == 25.00
    assert report.months == ["2026-10", "2026-11"]


def test_idle_eip_flagged_high_confidence():
    text = _csv(
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-ElasticIP:IdleAddress,3.60,eipalloc-1,\n"
    )
    report = analyze_csv_text(text)
    assert len(report.waste_flags) == 1
    flag = report.waste_flags[0]
    assert flag.rule == "idle_elastic_ip"
    assert flag.confidence == "high"
    assert flag.monthly_cost_usd == 3.60
    assert report.estimated_savings_usd == 3.60


def test_unattached_volume_needs_false_tag():
    # Tagged false -> flagged. No tag -> unknown, never flagged.
    text = _csv(
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-EBS:VolumeUsage.gp3,10.00,vol-1,false\n"
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-EBS:VolumeUsage.gp3,10.00,vol-2,\n"
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-EBS:VolumeUsage.gp3,10.00,vol-3,true\n"
    )
    report = analyze_csv_text(text)
    assert [f.resource_id for f in report.waste_flags] == ["vol-1"]
    assert report.unknown_attachment_volumes == 1


def test_idle_load_balancer_needs_no_traffic():
    text = _csv(
        "2026-11-01T00:00:00Z,AWSELB,APS1-LoadBalancerUsage,16.20,lb-idle,\n"
        "2026-11-01T00:00:00Z,AWSELB,APS1-LoadBalancerUsage,16.20,lb-busy,\n"
        "2026-11-01T00:00:00Z,AWSELB,APS1-LoadBalancer-DataProcessing-Bytes,2.00,lb-busy,\n"
    )
    report = analyze_csv_text(text)
    flagged = [f.resource_id for f in report.waste_flags
               if f.rule == "idle_load_balancer"]
    assert flagged == ["lb-idle"]


def test_snapshot_is_review_flag_not_proof():
    text = _csv(
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-EBS:SnapshotUsage,12.00,snap-1,\n"
    )
    report = analyze_csv_text(text)
    assert len(report.waste_flags) == 1
    assert report.waste_flags[0].confidence == "medium"


def test_savings_counts_latest_month_only():
    # Same idle EIP in two months: savings must be one month's cost,
    # not the sum of both months.
    text = _csv(
        "2026-10-01T00:00:00Z,AmazonEC2,APS1-ElasticIP:IdleAddress,3.60,eipalloc-1,\n"
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-ElasticIP:IdleAddress,3.60,eipalloc-1,\n"
    )
    report = analyze_csv_text(text)
    assert len(report.waste_flags) == 2
    assert report.estimated_savings_usd == 3.60


def test_unreadable_rows_skipped_not_crash():
    text = _csv(
        "not-a-date,AmazonEC2,APS1-BoxUsage:t3.large,10.00,i-1,\n"
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-BoxUsage:t3.large,not-a-number,i-1,\n"
        "2026-11-01T00:00:00Z,AmazonEC2,APS1-BoxUsage:t3.large,10.00,i-1,\n"
    )
    rows, skipped = parse_cur_csv(text)
    assert skipped == 2
    assert len(rows) == 1
    assert build_report(rows, skipped).total_usd == 10.00


def test_empty_file_gives_empty_report():
    report = analyze_csv_text(HEADER)
    assert report.rows_parsed == 0
    assert report.total_usd == 0.0
    assert report.waste_flags == []
    assert report.estimated_savings_usd == 0.0
