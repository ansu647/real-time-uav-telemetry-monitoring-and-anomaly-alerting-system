"""FastAPI endpoint integration tests (health, samples, upload, rules, CSV, errors)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import build_synthetic_ulog_bytes


def test_health_and_seeded_samples(api_client: TestClient) -> None:
    health = api_client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["app_title"] == "Real-Time UAV Telemetry Monitoring and Anomaly Alerting System"

    samples = api_client.get("/api/samples")
    assert samples.status_code == 200
    sample_ids = {s["sample_id"] for s in samples.json()}
    assert "px4-sitl-events" in sample_ids

    flights = api_client.get("/api/flights")
    assert flights.status_code == 200
    assert len(flights.json()) >= 1


def test_upload_evaluate_export_and_delete_flow(api_client: TestClient) -> None:
    raw = build_synthetic_ulog_bytes()
    upload = api_client.post(
        "/api/flights/upload",
        files={"file": ("test_flight.ulg", raw, "application/octet-stream")},
    )
    assert upload.status_code == 200
    detail = upload.json()
    flight_id = detail["metadata"]["flight_id"]
    assert detail["metadata"]["file_name"] == "test_flight.ulg"
    # Default thresholds flag low battery (14.2 < 14.4), GPS gap (2.5s > 1.0s), alt_rate (7 > 5), speed_rate (10 > 8)
    assert len(detail["alerts"]) == 4

    # Re-evaluate with relaxed thresholds -> 0 alerts
    reeval = api_client.post(
        f"/api/flights/{flight_id}/evaluate",
        json={
            "low_battery_voltage_v": 12.0,
            "gps_gap_max_sec": 5.0,
            "max_alt_rate_mps": 20.0,
            "max_speed_rate_mps2": 20.0,
        },
    )
    assert reeval.status_code == 200
    assert len(reeval.json()["alerts"]) == 0

    # Export CSV
    csv_resp = api_client.get(
        f"/api/flights/{flight_id}/export.csv?channels=altitude_m,battery_voltage_v"
    )
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "altitude_m (m)" in csv_resp.text

    # Delete uploaded flight
    deleted = api_client.delete(f"/api/flights/{flight_id}")
    assert deleted.status_code == 200
    assert api_client.get(f"/api/flights/{flight_id}").status_code == 404


def test_api_error_responses(api_client: TestClient) -> None:
    # Bad extension
    bad_ext = api_client.post(
        "/api/flights/upload",
        files={"file": ("bad.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400
    assert "Unsupported file extension" in bad_ext.json()["detail"]

    # Corrupt .ulg header
    bad_magic = api_client.post(
        "/api/flights/upload",
        files={"file": ("corrupt.ulg", b"not-a-valid-ulog", "application/octet-stream")},
    )
    assert bad_magic.status_code == 400
    assert "Invalid ULog" in bad_magic.json()["detail"]

    # Non-existent flight
    assert api_client.get("/api/flights/nonexistent-id").status_code == 404
    assert api_client.get("/api/flights/nonexistent-id/export.csv?channels=altitude_m").status_code == 404

    # Export with empty or unknown channels
    flights = api_client.get("/api/flights").json()
    first_id = flights[0]["flight_id"]
    bad_export = api_client.get(f"/api/flights/{first_id}/export.csv?channels=nonexistent_channel")
    assert bad_export.status_code == 400


def test_remote_upload_disabled_and_oversized_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.app.main import create_app

    # 1. Remote uploads disabled -> 403
    monkeypatch.setenv("ALLOW_REMOTE_UPLOADS", "false")
    disabled_client = TestClient(create_app(db_path=tmp_path / "disabled.db"))
    assert disabled_client.get("/health").json()["allow_remote_uploads"] is False
    resp_disabled = disabled_client.post(
        "/api/flights/upload",
        files={"file": ("sample.ulg", build_synthetic_ulog_bytes(), "application/octet-stream")},
    )
    assert resp_disabled.status_code == 403

    # 2. Oversized upload (> MAX_UPLOAD_MB=1) -> 413
    monkeypatch.setenv("ALLOW_REMOTE_UPLOADS", "true")
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    sized_client = TestClient(create_app(db_path=tmp_path / "sized.db"))
    too_big = b"ULog\x01\x12\x35" + b"\x00" * (1024 * 1024 + 32)
    resp_big = sized_client.post(
        "/api/flights/upload",
        files={"file": ("too_big.ulg", too_big, "application/octet-stream")},
    )
    assert resp_big.status_code == 413


def test_spa_static_serving_when_dist_present(tmp_path: Path) -> None:
    from backend.app.main import create_app

    dist_dir = tmp_path / "dist"
    (dist_dir / "assets").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>UAV SPA</body></html>", encoding="utf-8")
    client = TestClient(create_app(db_path=tmp_path / "spa.db", frontend_dist=dist_dir))

    root = client.get("/")
    assert root.status_code == 200
    assert "UAV SPA" in root.text

    deep_link = client.get("/flights/demo")
    assert deep_link.status_code == 200
    assert "UAV SPA" in deep_link.text

    unknown_api = client.get("/api/does-not-exist")
    assert unknown_api.status_code == 404

