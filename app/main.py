"""Rupee Radar — FastAPI dashboard.

Routes:
  GET  /            dashboard (plain HTML, no framework)
  GET  /health      liveness check
  GET  /api/report  latest report as JSON (sample data on first run)
  POST /api/upload  upload a CUR-format CSV, analyse it, store the report

No AWS credentials, no live AWS calls: the only input is a CSV file
the user uploads, or the bundled generated sample data.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from . import db as dbmod
from .analyzer import analyze_csv_text, build_report, parse_cur_csv

BASE = Path(__file__).resolve().parent.parent
SAMPLE_CSV = BASE / "data" / "sample-billing-oct-nov-2026.csv"
STATIC_DIR = BASE / "static"

app = FastAPI(title="Rupee Radar", version="0.1.0")

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB — a CUR export is far smaller


def _load_sample_report() -> dict:
    conn = dbmod.connect()
    try:
        existing = dbmod.latest_report(conn)
        if existing:
            return existing
        text = SAMPLE_CSV.read_text(encoding="utf-8")
        report = analyze_csv_text(text)
        rows, _ = parse_cur_csv(text)
        dbmod.store_rows(conn, rows)
        dbmod.store_report(conn, "sample-data", report.to_dict())
        return report.to_dict()
    finally:
        conn.close()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "rupee-radar"}


@app.get("/")
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")


@app.get("/api/report")
def get_report() -> JSONResponse:
    return JSONResponse(_load_sample_report())


@app.post("/api/upload")
async def upload_csv(file: UploadFile = File(...)) -> JSONResponse:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            return JSONResponse(
                {"error": "File too large. Upload a CUR-format CSV under 5 MB."},
                status_code=413,
            )
        chunks.append(chunk)
    raw = b"".join(chunks)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return JSONResponse(
            {"error": "File is not valid UTF-8 text. Upload a CUR-format CSV."},
            status_code=400,
        )
    rows, skipped = parse_cur_csv(text)
    if not rows:
        return JSONResponse(
            {"error": "No readable billing rows found. Check the file is a CUR-format CSV."},
            status_code=400,
        )
    report = build_report(rows, skipped)
    conn = dbmod.connect()
    try:
        dbmod.store_rows(conn, rows)
        dbmod.store_report(conn, file.filename or "upload", report.to_dict())
    finally:
        conn.close()
    return JSONResponse(report.to_dict())
