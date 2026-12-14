"""Generate the sample CUR-format billing CSV for Rupee Radar.

The data is SYNTHETIC — invented for the demo, not real AWS billing.
It covers two months (Oct + Nov 2026) and deliberately includes the
waste patterns the analyzer looks for, so the demo shows real flags:

- 1 idle Elastic IP (Nov only)
- 2 unattached EBS volumes, tagged Attached=false (both months)
- EBS snapshot storage (both months)
- 1 load balancer with hours but no traffic (Nov only)
- 1 healthy load balancer with traffic, for contrast

Run:  python scripts/generate_sample.py
Writes: data/sample-billing-oct-nov-2026.csv
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "data" / "sample-billing-oct-nov-2026.csv"

COLUMNS = [
    "identity/LineItemId",
    "identity/TimeInterval",
    "lineItem/UsageStartDate",
    "lineItem/UsageEndDate",
    "lineItem/ProductCode",
    "lineItem/UsageType",
    "lineItem/Operation",
    "lineItem/UsageAmount",
    "lineItem/UnblendedCost",
    "lineItem/CurrencyCode",
    "lineItem/ResourceId",
    "product/ProductName",
    "product/region",
    "resourceTags/user:Attached",
    "resourceTags/user:Name",
]

random.seed(20261103)  # deterministic: same file every run


def day_lines(month: str, days: int, rows: list[dict], line_no: int) -> int:
    """Append one month of daily usage lines. Returns next line number."""
    prefix = f"2026-{month}"

    def add(day, product, usage_type, operation, amount, cost,
            resource="", name="", attached=""):
        nonlocal line_no
        line_no += 1
        rows.append({
            "identity/LineItemId": f"sample-line-{line_no:05d}",
            "identity/TimeInterval": f"2026-{month}-01T00:00:00Z/2026-{month}-{days}T23:59:59Z",
            "lineItem/UsageStartDate": f"{prefix}-{day:02d}T00:00:00Z",
            "lineItem/UsageEndDate": f"{prefix}-{day:02d}T23:59:59Z",
            "lineItem/ProductCode": product,
            "lineItem/UsageType": usage_type,
            "lineItem/Operation": operation,
            "lineItem/UsageAmount": f"{amount:.4f}",
            "lineItem/UnblendedCost": f"{cost:.4f}",
            "lineItem/CurrencyCode": "USD",
            "lineItem/ResourceId": resource,
            "product/ProductName": product,
            "product/region": "ap-south-1",
            "resourceTags/user:Attached": attached,
            "resourceTags/user:Name": name,
        })

    # EC2 — the main compute bill. Nov runs a bigger instance set.
    ec2_daily = 18.40 if month == "10" else 26.90
    for day in range(1, days + 1):
        jitter = random.uniform(-0.6, 0.6)
        add(day, "AmazonEC2", "APS1-BoxUsage:t3.large", "RunInstances",
            24, ec2_daily + jitter, "i-0a1b2c3d4e5f6001", "web-server")
        add(day, "AmazonEC2", "APS1-BoxUsage:t3.medium", "RunInstances",
            24, 6.10 + random.uniform(-0.2, 0.2), "i-0a1b2c3d4e5f6002", "worker")

    # EBS — attached volumes on the two instances.
    for day in range(1, days + 1):
        add(day, "AmazonEC2", "APS1-EBS:VolumeUsage.gp3", "CreateVolume",
            100, 3.20, "vol-0a1b2c3d4e5f6001", "web-data", "true")
        add(day, "AmazonEC2", "APS1-EBS:VolumeUsage.gp3", "CreateVolume",
            50, 1.60, "vol-0a1b2c3d4e5f6002", "worker-data", "true")

    # EBS — two UNATTACHED volumes (leftover from deleted instances).
    for day in range(1, days + 1):
        add(day, "AmazonEC2", "APS1-EBS:VolumeUsage.gp2", "CreateVolume",
            200, 6.40, "vol-0deadbeef0000001", "old-project-disk", "false")
        add(day, "AmazonEC2", "APS1-EBS:VolumeUsage.gp2", "CreateVolume",
            120, 3.84, "vol-0deadbeef0000002", "temp-migration-disk", "false")

    # EBS snapshots — charged every month, never reviewed.
    snap_daily = 4.10 if month == "10" else 4.90
    for day in range(1, days + 1):
        add(day, "AmazonEC2", "APS1-EBS:SnapshotUsage", "CreateSnapshot",
            410, snap_daily, "snap-0a1b2c3d4e5f6001", "nightly-backup")

    # S3 storage + requests.
    for day in range(1, days + 1):
        add(day, "AmazonS3", "APS1-TimedStorage-ByteHrs", "StandardStorage",
            850, 2.05, "", "app-assets")
        if day % 3 == 0:
            add(day, "AmazonS3", "APS1-Requests-Tier1", "PutObject",
                12000, 0.42, "", "app-assets")

    # RDS — small database, steady.
    rds_daily = 9.80 if month == "10" else 9.80
    for day in range(1, days + 1):
        add(day, "AmazonRDS", "APS1-InstanceUsage:db.t3.small", "CreateDBInstance",
            24, rds_daily, "db-0a1b2c3d4e5f6001", "app-db")

    # Lambda — tiny, pay-per-use.
    for day in range(1, days + 1):
        add(day, "AWSLambda", "APS1-Lambda-GB-Second", "Invoke",
            42000, 0.71, "", "api-handler")

    # CloudFront — grows in Nov (more traffic).
    cf_daily = 3.30 if month == "10" else 5.60
    for day in range(1, days + 1):
        add(day, "AmazonCloudFront", "APS1-DataTransfer-Out-Bytes", "GetObject",
            95, cf_daily, "", "cdn")

    # Load balancers: one healthy (hours + traffic), one idle in Nov.
    for day in range(1, days + 1):
        add(day, "AWSELB", "APS1-LoadBalancerUsage", "LoadBalancing",
            24, 5.40, "lb-0a1b2c3d4e5f6001", "web-lb")
        add(day, "AWSELB", "APS1-LoadBalancer-DataProcessing-Bytes", "LoadBalancing",
            18, 1.15, "lb-0a1b2c3d4e5f6001", "web-lb")
    if month == "11":
        for day in range(1, days + 1):
            # Idle LB: billed for hours, zero traffic lines for this resource.
            add(day, "AWSELB", "APS1-LoadBalancerUsage", "LoadBalancing",
                24, 5.40, "lb-0deadbeef0000001", "staging-lb-forgotten")

    # Idle Elastic IP — allocated in Nov, attached to nothing.
    if month == "11":
        for day in range(1, days + 1):
            add(day, "AmazonEC2", "APS1-ElasticIP:IdleAddress", "AllocateAddress",
                24, 1.20, "eipalloc-0deadbeef0000001", "spare-ip")

    return line_no


def main() -> None:
    rows: list[dict] = []
    line_no = 0
    line_no = day_lines("10", 31, rows, line_no)
    line_no = day_lines("11", 30, rows, line_no)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    total = sum(float(r["lineItem/UnblendedCost"]) for r in rows)
    print(f"wrote {OUT} ({len(rows)} rows, total ${total:,.2f})")


if __name__ == "__main__":
    main()
