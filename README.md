# Rupee Radar — your cloud bill, in plain English

Reads an AWS Cost and Usage Report (CUR) CSV export and explains it in plain English, INR-first: what you spent, what changed since last month, and which waste to check first.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688.svg)](https://fastapi.tiangolo.com/)
[![Tests: 14 passing](https://img.shields.io/badge/tests-14%20passing-brightgreen.svg)](#testing)

```
$ python -m cli.report data/sample-billing-oct-nov-2026.csv

  ₹  RUPEE RADAR — your cloud bill, in plain English
  • Total spend across 2 month(s): ₹382,642.41 ($4,582.54).
  • Biggest cost is AmazonEC2: ₹248,507.17 (64.9% of the bill).
  • Month over month, spend is up 23.6% (2026-10 → 2026-11).
  • Found 8 waste flag(s). Fixing all of them could save about ₹54,458.70 per month ($652.20).
```

## What it is

A first AWS bill is a wall of line items — `APS1-EBS:VolumeUsage.gp3`, `ElasticIP:IdleAddress` — and a beginner can't tell what's normal, or what's leaking away on forgotten resources: unattached disks, idle IPs, snapshots.

Rupee Radar reads a CUR CSV export and turns it into a plain-English report: top services by spend, month-over-month change, waste flags detectable from billing data, and an estimated monthly saving. Two interfaces, same report: a web dashboard and a CLI. Upload your own CUR export in the dashboard, or point the CLI at any CUR CSV.

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m cli.report data/sample-billing-oct-nov-2026.csv
```

To run the dashboard instead:

```bash
.venv/bin/python -m uvicorn app.main:app --port 8101
# open http://localhost:8101
```

## Features

| Feature | What it does |
|---|---|
| Top services by spend | Ranks services with each one's share |
| Month-over-month change | Spend up or down, in % and ₹ |
| Waste flags | Idle Elastic IPs, unattached EBS volumes, snapshot spend to review, load balancers billed with no traffic |
| Estimated savings | What fixing the latest month's flags would save per month, in ₹ |
| Plain-English report | Same report as a web dashboard and as CLI text (or `--json`) |
| SQLite storage | Billing rows and report snapshots persisted locally |
| Confidence labels | Each flag labelled high or medium confidence; rows that can't be checked are counted, not hidden |

## Example output

Run on the included sample file, `data/sample-billing-oct-nov-2026.csv` — 873 rows of generated data for Oct–Nov 2026 (synthetic, not a real bill):

| Figure | Value |
|---|---|
| Total spend (Oct + Nov 2026) | ₹382,642.41 ($4,582.54) |
| October 2026 | ₹171,144.29 ($2,049.63) |
| November 2026 | ₹211,498.12 ($2,532.91) |
| Month-over-month change | +23.6% |
| Biggest cost | AmazonEC2 — ₹248,507.17, 64.9% of the bill |
| Next services | AmazonRDS 13.0% · AWSELB 12.3% · AmazonCloudFront 5.9% · AmazonS3 2.9% · AWSLambda 0.9% |
| Waste flags found | 8 (1 idle Elastic IP, 2 unattached EBS volumes × 2 months, 1 EBS snapshot × 2 months, 1 idle load balancer) |
| Estimated savings | ₹54,458.70/month ($652.20) — latest month's flags only |

USD uses a fixed demo rate of 83.50 INR/USD, stated on every screen and in every report. Savings counts only the latest month's flags — a monthly run-rate.

## Tech stack

| Layer | Technology | Why |
|---|---|---|
| Language | Python 3.12 | Analysis and API in one language |
| API | FastAPI + Uvicorn | Dashboard, health check, report and CSV upload endpoints |
| Storage | SQLite | Billing rows and report snapshots, no server to run |
| CLI | Standard library | Same report as text, no extra dependencies |
| Sample data | Deterministic generator | Re-running `scripts/generate_sample.py` reproduces the same file |

## Project structure

```
rupee-radar/
├── app/
│   ├── analyzer.py     # CUR parsing, ranking, MoM, waste flags, savings
│   ├── db.py           # SQLite storage (billing rows + report snapshots)
│   └── main.py         # FastAPI app: /, /health, /api/report, /api/upload
├── cli/
│   └── report.py       # CLI: same report as text or --json
├── data/
│   └── sample-billing-oct-nov-2026.csv   # generated sample data (873 rows)
├── scripts/
│   └── generate_sample.py                # deterministic sample-data generator
├── static/
│   └── index.html      # dashboard (plain HTML + vanilla JS, no framework)
├── terraform/
│   ├── main.tf         # ECS Fargate + ALB skeleton (NOT APPLIED)
│   ├── variables.tf
│   └── outputs.tf
├── tests/
│   ├── test_analyzer.py   # 9 tests
│   └── test_api.py        # 5 tests (TestClient, no live server)
├── Dockerfile
├── requirements.txt
└── README.md
```

## Testing

```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest tests/ -q
```

14 tests, all passing (9 analyzer + 5 API), verified 3 Dec 2026. Server verified the same day on port 8101: `GET /health` returns `{"status": "ok"}`, `GET /api/report` matches the CLI — 873 rows, ₹382,642.41 total, +23.6% MoM, 8 flags, ₹54,458.70 savings — and `GET /` serves the dashboard.

## Limits

- **CUR-format exports only.** It does not read AWS Cost Explorer, the Billing console, or any other format.
- **No live AWS API calls, no AWS credentials.** It only reads CSV files you give it. It cannot see your real bill unless you upload an export.
- **Sample data is generated, not real billing data.** The figures above come from the synthetic file in `data/`; they demonstrate the tool, not anyone's actual spend.
- **Terraform was not applied.** `terraform/` is a deployment skeleton (Docker image → ECR → ECS Fargate + ALB). It has never been run against a real AWS account and would create billable resources if applied — review it first.
- **Fixed exchange rate.** 83.50 INR/USD is a demo constant, not a live rate.
- **Flags are heuristics, not proof.** An unattached volume is only flagged when the export carries an `Attached=false` tag; volumes with no tag are never flagged. Snapshot spend proves storage exists, not that a snapshot is safe to delete. Confirm in the AWS console before deleting anything.
- **Runs locally only.** Not deployed anywhere.

## Contributing

Personal project by Vinod Guruswamy. Issues and suggestions are welcome.

## License

MIT — see [LICENSE](LICENSE).
