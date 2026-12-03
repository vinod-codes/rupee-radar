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
