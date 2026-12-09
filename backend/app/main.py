"""FastAPI application for Real-Time UAV Telemetry Monitoring and Anomaly Alerting System."""

from __future__ import annotations

import os
import re
import tempfile
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from .exporter import export_channels_to_csv
from .models import (
    FlightDetailResponse,
    FlightMetadata,
    HealthResponse,
    RuleThresholds,
    SampleDatasetDescriptor,
)
from .parser import InvalidULogError, ParsedULogData, parse_ulog_file, validate_ulog_bytes
from .rules import evaluate_anomaly_rules
from .storage import TelemetryStore

APP_TITLE = "Real-Time UAV Telemetry Monitoring and Anomaly Alerting System"
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_SAMPLES_DIR = REPO_ROOT / "data_samples"
FRONTEND_DIST_DIR = REPO_ROOT / "frontend" / "dist"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int = 1, maximum: int = 50) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        val = int(raw)
        return max(minimum, min(maximum, val))
    except ValueError:
        return default


SAMPLE_CATALOG: dict[str, dict[str, object]] = {
    "px4-sitl-events": {
        "file_name": "px4_sitl_events_sample.ulg",
        "title": "PX4 SITL Simulation Log (4S Battery, GPS, Attitude, Local Pos)",
        "description": (
            "Recorded PX4 Software-in-the-Loop (SITL) sample log from PX4/pyulog (BSD-3-Clause). "
            "Includes 4S battery voltage drain (16.20V to 15.75V), GPS fix transitions, attitude, and altitude."
        ),
        "source_url": "https://github.com/PX4/pyulog/blob/main/test/sample_px4_events.ulg",
        "license_name": "BSD-3-Clause",
        "is_simulated": True,
        "source_label": "Recorded Sample (PX4 SITL Simulation, BSD-3-Clause)",
    },
    "px4-cubeorange-bench": {
        "file_name": "px4_cubeorange_sample.ulg",
        "title": "PX4 CubeOrange Hardware Bench Log (Truncated Fixture)",
        "description": (
            "Shortened hardware autopilot fixture (CUBEPILOT_CUBEORANGE, PX4 v1.11.2) from PX4/pyulog "
            "(BSD-3-Clause). Demonstrates multi-instance battery topics and legacy integer-scaled GPS fields."
        ),
        "source_url": "https://github.com/PX4/pyulog/blob/main/test/sample_log_small.ulg",
        "license_name": "BSD-3-Clause",
        "is_simulated": False,
        "source_label": "Recorded Sample (CubeOrange Hardware Fixture, BSD-3-Clause)",
    },
}


def _build_flight_detail(
    parsed: ParsedULogData,
    *,
    flight_id: str,
    source_type: str,
    source_label: str,
    thresholds: RuleThresholds,
    is_simulated_override: bool | None = None,
) -> FlightDetailResponse:
    summaries, alerts = evaluate_anomaly_rules(parsed.full_series, thresholds)
    available_channels = [ch.channel_id for ch in parsed.channels if ch.available]
    is_sim = is_simulated_override if is_simulated_override is not None else parsed.is_simulated

    metadata = FlightMetadata(
        flight_id=flight_id,
        file_name=parsed.file_name,
        source_type="sample" if source_type == "sample" else "uploaded",
        source_label=source_label,
        is_simulated=is_sim,
        hardware_name=parsed.hardware_name,
        firmware_branch=parsed.firmware_branch,
        os_name=parsed.os_name,
        duration_sec=parsed.duration_sec,
        data_span_sec=parsed.data_span_sec,
        topic_count=len(parsed.topics),
        available_channels=available_channels,
        non_monotonic_total=parsed.non_monotonic_total,
        alert_count=len(alerts),
        created_at=datetime.now(UTC).isoformat(),
    )
    return FlightDetailResponse(
        metadata=metadata,
        topics=parsed.topics,
        channels=parsed.channels,
        series=parsed.series,
        rule_summaries=summaries,
        alerts=alerts,
        thresholds=thresholds,
        telemetry_notes=parsed.telemetry_notes,
    )


def create_app(
    db_path: Path | None = None,
    samples_dir: Path | None = None,
    frontend_dist: Path | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_db_path = db_path or Path(
        os.getenv("SQLITE_DB_PATH", str(REPO_ROOT / "backend" / "data" / "telemetry.db"))
    )
    resolved_samples = samples_dir or DATA_SAMPLES_DIR
    resolved_dist = frontend_dist or FRONTEND_DIST_DIR
    max_upload_mb = _env_int("MAX_UPLOAD_MB", 10, minimum=1, maximum=25)
    public_demo_mode = _env_bool("PUBLIC_DEMO_MODE", False)
    allow_remote_uploads = _env_bool("ALLOW_REMOTE_UPLOADS", True)

    store = TelemetryStore(resolved_db_path)

    def seed_samples() -> None:
        default_thresholds = RuleThresholds()
        for sample_id, info in SAMPLE_CATALOG.items():
            sample_path = resolved_samples / str(info["file_name"])
            if not sample_path.exists():
                continue
            existing = store.get_flight(sample_id)
            if existing is not None:
                continue
            parsed = parse_ulog_file(sample_path, display_name=str(info["file_name"]))
            detail = _build_flight_detail(
                parsed,
                flight_id=sample_id,
                source_type="sample",
                source_label=str(info["source_label"]),
                thresholds=default_thresholds,
                is_simulated_override=bool(info["is_simulated"]),
            )
            store.save_flight(detail, full_series=parsed.full_series)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        seed_samples()
        yield

    app = FastAPI(
        title=APP_TITLE,
        description="Post-flight PX4 .ulg telemetry parsing, visualization, and explainable rule-based alerts.",
        version="0.1.0",
        lifespan=lifespan,
    )

    cors_raw = os.getenv("CORS_ALLOW_ORIGINS", "http://localhost:5173")
    cors_origins = [o.strip() for o in cors_raw.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )

    # Ensure samples are seeded even if lifespan is bypassed in minimal test setups.
    seed_samples()

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    def health_check() -> HealthResponse:
        return HealthResponse(
            status="ok",
            app_title=APP_TITLE,
            public_demo_mode=public_demo_mode,
            allow_remote_uploads=allow_remote_uploads,
            max_upload_mb=max_upload_mb,
        )

    @app.get("/api/samples", response_model=list[SampleDatasetDescriptor], tags=["samples"])
    def list_samples() -> list[SampleDatasetDescriptor]:
        items: list[SampleDatasetDescriptor] = []
        for sample_id, info in SAMPLE_CATALOG.items():
            sample_path = resolved_samples / str(info["file_name"])
            if not sample_path.exists():
                continue
            items.append(
                SampleDatasetDescriptor(
                    sample_id=sample_id,
                    file_name=str(info["file_name"]),
                    title=str(info["title"]),
                    description=str(info["description"]),
                    source_url=str(info["source_url"]),
                    license_name=str(info["license_name"]),
                    is_simulated=bool(info["is_simulated"]),
                    size_bytes=sample_path.stat().st_size,
                )
            )
        return items

    @app.post("/api/samples/{sample_id}/load", response_model=FlightDetailResponse, tags=["samples"])
    def load_sample_flight(
        sample_id: str,
        thresholds: RuleThresholds | None = None,
    ) -> FlightDetailResponse:
        info = SAMPLE_CATALOG.get(sample_id)
        if info is None:
            raise HTTPException(status_code=404, detail="Requested sample dataset was not found.")
        sample_path = resolved_samples / str(info["file_name"])
        if not sample_path.exists():
            raise HTTPException(status_code=404, detail="Sample file is unavailable on disk.")
        active_thresholds = thresholds or RuleThresholds()
        parsed = parse_ulog_file(sample_path, display_name=str(info["file_name"]))
        detail = _build_flight_detail(
            parsed,
            flight_id=sample_id,
            source_type="sample",
            source_label=str(info["source_label"]),
            thresholds=active_thresholds,
            is_simulated_override=bool(info["is_simulated"]),
        )
        store.save_flight(detail, full_series=parsed.full_series)
        return detail

    @app.get("/api/flights", response_model=list[FlightMetadata], tags=["flights"])
    def list_flights() -> list[FlightMetadata]:
        return store.list_flights()

    @app.get("/api/flights/{flight_id}", response_model=FlightDetailResponse, tags=["flights"])
    def get_flight(flight_id: str) -> FlightDetailResponse:
        detail = store.get_flight(flight_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="Flight record not found.")
        return detail

    @app.post("/api/flights/upload", response_model=FlightDetailResponse, tags=["flights"])
    async def upload_ulog_flight(
        file: Annotated[UploadFile, File(...)],
        low_battery_voltage_v: float = Query(default=14.4, ge=0.0, le=100.0),
        gps_gap_max_sec: float = Query(default=1.0, gt=0.0, le=60.0),
        max_alt_rate_mps: float = Query(default=5.0, gt=0.0, le=100.0),
        max_speed_rate_mps2: float = Query(default=8.0, gt=0.0, le=100.0),
    ) -> FlightDetailResponse:
        if not allow_remote_uploads:
            raise HTTPException(
                status_code=403,
                detail="Remote .ulg uploads are disabled in this public demo. Use the bundled sample flights or run locally.",
            )

        raw_name = Path(file.filename or "upload.ulg").name
        safe_name = re.sub(r"[\x00-\x1f\x7f]+", "_", raw_name) or "upload.ulg"
        max_bytes = max_upload_mb * 1024 * 1024
        # Read bounded payload (+1 byte sentinel to reject oversized uploads safely)
        raw_bytes = await file.read(max_bytes + 1)
        await file.close()

        if len(raw_bytes) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds the {max_upload_mb} MB size limit.",
            )

        try:
            validate_ulog_bytes(raw_bytes, safe_name, max_bytes=max_bytes)
        except InvalidULogError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        thresholds = RuleThresholds(
            low_battery_voltage_v=low_battery_voltage_v,
            gps_gap_max_sec=gps_gap_max_sec,
            max_alt_rate_mps=max_alt_rate_mps,
            max_speed_rate_mps2=max_speed_rate_mps2,
        )

        # Process inside an ephemeral temp directory and remove the raw log immediately afterward.
        with tempfile.TemporaryDirectory(prefix="uav_ulg_") as tmp_dir:
            temp_ulog = Path(tmp_dir) / "uploaded.ulg"
            temp_ulog.write_bytes(raw_bytes)
            try:
                parsed = parse_ulog_file(temp_ulog, display_name=safe_name)
            except InvalidULogError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        flight_id = f"flight-{uuid.uuid4().hex[:10]}"
        detail = _build_flight_detail(
            parsed,
            flight_id=flight_id,
            source_type="uploaded",
            source_label="Uploaded Recorded Log (temporary upload deleted after parsing)",
            thresholds=thresholds,
        )
        store.save_flight(detail, full_series=parsed.full_series)
        return detail

    @app.post("/api/flights/{flight_id}/evaluate", response_model=FlightDetailResponse, tags=["flights"])
    def re_evaluate_flight(flight_id: str, thresholds: RuleThresholds) -> FlightDetailResponse:
        updated = store.update_evaluations_atomic(
            flight_id,
            thresholds,
            evaluate_anomaly_rules,
        )
        if updated is None:
            raise HTTPException(status_code=404, detail="Flight record not found.")
        return updated

    @app.get("/api/flights/{flight_id}/export.csv", tags=["flights"])
    def export_flight_csv(
        flight_id: str,
        channels: str = Query(
            ...,
            description="Comma-separated channel IDs to export (e.g. altitude_m,battery_voltage_v).",
        ),
    ) -> Response:
        detail = store.get_flight(flight_id)
        full_series = store.get_full_series(flight_id)
        if detail is None or full_series is None:
            raise HTTPException(status_code=404, detail="Flight record not found.")

        requested = [c.strip() for c in channels.split(",") if c.strip()]
        if not requested:
            raise HTTPException(status_code=400, detail="Specify at least one channel ID to export.")

        try:
            csv_body = export_channels_to_csv(
                full_series,
                requested,
                flight_name=detail.metadata.file_name,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        safe_stem = (
            re.sub(r"[^A-Za-z0-9._-]+", "_", Path(detail.metadata.file_name).stem).strip("._")
            or "flight"
        )
        headers = {
            "Content-Disposition": f'attachment; filename="{safe_stem}_telemetry.csv"',
            "X-Content-Type-Options": "nosniff",
        }
        return Response(content=csv_body, media_type="text/csv; charset=utf-8", headers=headers)

    @app.delete("/api/flights/{flight_id}", tags=["flights"])
    def delete_flight(flight_id: str) -> dict[str, str]:
        if flight_id in SAMPLE_CATALOG:
            raise HTTPException(
                status_code=400,
                detail="Bundled sample flights cannot be deleted; use Load Sample to reset thresholds.",
            )
        removed = store.delete_flight(flight_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Flight record not found.")
        return {"status": "deleted", "flight_id": flight_id}

    # Serve built Vite SPA on same origin when frontend/dist exists (Render Free / production mode)
    if resolved_dist.exists() and (resolved_dist / "index.html").exists():
        assets_dir = resolved_dist / "assets"
        if assets_dir.exists():
            from fastapi.staticfiles import StaticFiles

            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_spa_root() -> FileResponse:
            return FileResponse(str(resolved_dist / "index.html"))

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa_fallback(full_path: str) -> FileResponse:
            if full_path.startswith("api/") or full_path == "api":
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate = (resolved_dist / full_path).resolve()
            dist_root = resolved_dist.resolve()
            if candidate.is_file() and candidate.is_relative_to(dist_root):
                return FileResponse(str(candidate))
            return FileResponse(str(resolved_dist / "index.html"))

    return app


app = create_app()
