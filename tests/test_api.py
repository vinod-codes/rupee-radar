"""API tests for Rupee Radar — uses FastAPI's TestClient, no live server."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample-billing-oct-nov-2026.csv"


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_dashboard_page_loads():
    response = client.get("/")
    assert response.status_code == 200
    assert "Rupee Radar" in response.text
    assert "Analyse my CSV" in response.text


def test_report_endpoint_returns_sample_figures():
    response = client.get("/api/report")
    assert response.status_code == 200
    data = response.json()
    assert data["rows_parsed"] == 873
    assert data["total_usd"] == 4582.54
    assert data["months"] == ["2026-10", "2026-11"]
    assert data["by_service"][0]["service"] == "AmazonEC2"
    assert len(data["waste_flags"]) == 8


def test_upload_replaces_report():
    files = {"file": ("my-bill.csv", SAMPLE.read_bytes(), "text/csv")}
    response = client.post("/api/upload", files=files)
    assert response.status_code == 200
    assert response.json()["total_usd"] == 4582.54


def test_upload_rejects_garbage():
    files = {"file": ("empty.csv", b"hello,not,a,bill\n1,2,3,4\n", "text/csv")}
    response = client.post("/api/upload", files=files)
    assert response.status_code == 400
    assert "error" in response.json()


def test_upload_rejects_oversized_file():
    big = b"x" * (5 * 1024 * 1024 + 1)
    files = {"file": ("big.csv", big, "text/csv")}
    response = client.post("/api/upload", files=files)
    assert response.status_code == 413
    assert "error" in response.json()
