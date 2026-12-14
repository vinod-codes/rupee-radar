"""SQLite storage for Rupee Radar.

Two tables:
- billing_rows: every parsed CUR row from the last upload (or the
  bundled sample data on first run).
- reports: one JSON snapshot per analysis, so the dashboard can show
  the last report even after a restart.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "rupee_radar.db"


def connect(db_path: str | Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS billing_rows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            month TEXT NOT NULL,
            product TEXT NOT NULL,
            usage_type TEXT NOT NULL,
            cost_usd REAL NOT NULL,
            resource_id TEXT NOT NULL DEFAULT '',
            attached_tag TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            source TEXT NOT NULL,
            report_json TEXT NOT NULL
        );
        """
    )
    return conn


def store_rows(conn: sqlite3.Connection, rows: list[dict]) -> int:
    conn.execute("DELETE FROM billing_rows")
    conn.executemany(
        "INSERT INTO billing_rows (month, product, usage_type, cost_usd,"
        " resource_id, attached_tag) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (r["month"], r["product"], r["usage_type"], r["cost_usd"],
             r["resource_id"], r["attached_tag"])
            for r in rows
        ],
    )
    conn.commit()
    return len(rows)


def load_rows(conn: sqlite3.Connection) -> list[dict]:
    cur = conn.execute(
        "SELECT month, product, usage_type, cost_usd, resource_id,"
        " attached_tag FROM billing_rows ORDER BY month, product"
    )
    return [dict(row) for row in cur.fetchall()]


def store_report(conn: sqlite3.Connection, source: str, report: dict) -> int:
    cur = conn.execute(
        "INSERT INTO reports (source, report_json) VALUES (?, ?)",
        (source, json.dumps(report)),
    )
    conn.commit()
    return cur.lastrowid


def latest_report(conn: sqlite3.Connection) -> dict | None:
    cur = conn.execute(
        "SELECT report_json FROM reports ORDER BY id DESC LIMIT 1"
    )
    row = cur.fetchone()
    return json.loads(row["report_json"]) if row else None
