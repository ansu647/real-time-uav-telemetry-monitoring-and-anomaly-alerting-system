"""Lightweight SQLite persistence using parameterized queries for flight metadata & alerts."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .models import (
    AnomalyAlert,
    ChannelSeries,
    FlightDetailResponse,
    FlightMetadata,
    RuleEvaluationSummary,
    RuleThresholds,
)


class TelemetryStore:
    """Stores parsed flight metadata, series payload, and rule-based alert summaries in SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS flights (
                    flight_id TEXT PRIMARY KEY,
                    file_name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_label TEXT NOT NULL,
                    is_simulated INTEGER,
                    hardware_name TEXT,
                    firmware_branch TEXT,
                    os_name TEXT,
                    duration_sec REAL NOT NULL,
                    data_span_sec REAL NOT NULL,
                    topic_count INTEGER NOT NULL,
                    available_channels_json TEXT NOT NULL,
                    non_monotonic_total INTEGER NOT NULL,
                    alert_count INTEGER NOT NULL,
                    detail_json TEXT NOT NULL,
                    full_series_json TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(flights)").fetchall()
            }
            if "full_series_json" not in cols:
                conn.execute("ALTER TABLE flights ADD COLUMN full_series_json TEXT")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    flight_id TEXT NOT NULL,
                    alert_id TEXT NOT NULL,
                    rule_id TEXT NOT NULL,
                    rule_name TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    t_sec REAL NOT NULL,
                    observed_value REAL NOT NULL,
                    threshold_value REAL NOT NULL,
                    unit TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    FOREIGN KEY (flight_id) REFERENCES flights(flight_id) ON DELETE CASCADE
                )
                """
            )

    def _upsert_in_conn(
        self,
        conn: sqlite3.Connection,
        detail: FlightDetailResponse,
        full_series: dict[str, ChannelSeries] | None = None,
    ) -> None:
        meta = detail.metadata
        detail_json = detail.model_dump_json()
        avail_json = json.dumps(meta.available_channels)
        is_sim_val = None if meta.is_simulated is None else int(meta.is_simulated)
        series_for_storage = full_series if full_series is not None else detail.series
        full_series_json = json.dumps(
            {k: v.model_dump() for k, v in series_for_storage.items()}
        )

        conn.execute(
            """
            INSERT INTO flights (
                flight_id, file_name, source_type, source_label, is_simulated,
                hardware_name, firmware_branch, os_name, duration_sec, data_span_sec,
                topic_count, available_channels_json, non_monotonic_total,
                alert_count, detail_json, full_series_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(flight_id) DO UPDATE SET
                file_name = excluded.file_name,
                source_type = excluded.source_type,
                source_label = excluded.source_label,
                is_simulated = excluded.is_simulated,
                hardware_name = excluded.hardware_name,
                firmware_branch = excluded.firmware_branch,
                os_name = excluded.os_name,
                duration_sec = excluded.duration_sec,
                data_span_sec = excluded.data_span_sec,
                topic_count = excluded.topic_count,
                available_channels_json = excluded.available_channels_json,
                non_monotonic_total = excluded.non_monotonic_total,
                alert_count = excluded.alert_count,
                detail_json = excluded.detail_json,
                full_series_json = COALESCE(excluded.full_series_json, flights.full_series_json),
                created_at = excluded.created_at
            """,
            (
                meta.flight_id,
                meta.file_name,
                meta.source_type,
                meta.source_label,
                is_sim_val,
                meta.hardware_name,
                meta.firmware_branch,
                meta.os_name,
                meta.duration_sec,
                meta.data_span_sec,
                meta.topic_count,
                avail_json,
                meta.non_monotonic_total,
                meta.alert_count,
                detail_json,
                full_series_json,
                meta.created_at,
            ),
        )
        conn.execute("DELETE FROM alerts WHERE flight_id = ?", (meta.flight_id,))
        for alert in detail.alerts:
            conn.execute(
                """
                INSERT INTO alerts (
                    flight_id, alert_id, rule_id, rule_name, severity, channel,
                    t_sec, observed_value, threshold_value, unit, explanation
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    meta.flight_id,
                    alert.alert_id,
                    alert.rule_id,
                    alert.rule_name,
                    alert.severity,
                    alert.channel,
                    alert.t_sec,
                    alert.observed_value,
                    alert.threshold_value,
                    alert.unit,
                    alert.explanation,
                ),
            )

    def save_flight(
        self,
        detail: FlightDetailResponse,
        full_series: dict[str, ChannelSeries] | None = None,
    ) -> None:
        """Insert or replace a flight record and its alert rows atomically."""
        with closing(self._connect()) as conn, conn:
            self._upsert_in_conn(conn, detail, full_series=full_series)

    def list_flights(self) -> list[FlightMetadata]:
        """Return summary metadata for all stored flights, uploaded/default sample first."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT flight_id, file_name, source_type, source_label, is_simulated,
                       hardware_name, firmware_branch, os_name, duration_sec, data_span_sec,
                       topic_count, available_channels_json, non_monotonic_total,
                       alert_count, created_at
                FROM flights
                ORDER BY CASE
                    WHEN source_type = 'uploaded' THEN 0
                    WHEN flight_id = 'px4-sitl-events' THEN 1
                    ELSE 2
                END ASC, created_at DESC
                """
            ).fetchall()

        items: list[FlightMetadata] = []
        for row in rows:
            is_sim = None if row["is_simulated"] is None else bool(row["is_simulated"])
            items.append(
                FlightMetadata(
                    flight_id=row["flight_id"],
                    file_name=row["file_name"],
                    source_type=row["source_type"],
                    source_label=row["source_label"],
                    is_simulated=is_sim,
                    hardware_name=row["hardware_name"],
                    firmware_branch=row["firmware_branch"],
                    os_name=row["os_name"],
                    duration_sec=row["duration_sec"],
                    data_span_sec=row["data_span_sec"],
                    topic_count=row["topic_count"],
                    available_channels=json.loads(row["available_channels_json"]),
                    non_monotonic_total=row["non_monotonic_total"],
                    alert_count=row["alert_count"],
                    created_at=row["created_at"],
                )
            )
        return items

    def get_flight(self, flight_id: str) -> FlightDetailResponse | None:
        """Fetch full parsed flight payload (with chart-sized series) by ID."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT detail_json FROM flights WHERE flight_id = ?",
                (flight_id,),
            ).fetchone()
        if row is None:
            return None
        return FlightDetailResponse.model_validate_json(row["detail_json"])

    def get_full_series(self, flight_id: str) -> dict[str, ChannelSeries] | None:
        """Fetch full-resolution cleaned series for rule evaluation and CSV export."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT detail_json, full_series_json FROM flights WHERE flight_id = ?",
                (flight_id,),
            ).fetchone()
        if row is None:
            return None
        if row["full_series_json"]:
            raw_map = json.loads(row["full_series_json"])
            return {k: ChannelSeries.model_validate(v) for k, v in raw_map.items()}
        detail = FlightDetailResponse.model_validate_json(row["detail_json"])
        return detail.series

    def update_evaluations_atomic(
        self,
        flight_id: str,
        thresholds: RuleThresholds,
        evaluate_fn: object,
    ) -> FlightDetailResponse | None:
        """Re-evaluate and persist alerts atomically inside one SQLite transaction."""
        with closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT detail_json, full_series_json FROM flights WHERE flight_id = ?",
                (flight_id,),
            ).fetchone()
            if row is None:
                return None
            detail = FlightDetailResponse.model_validate_json(row["detail_json"])
            if row["full_series_json"]:
                raw_map = json.loads(row["full_series_json"])
                full_series = {k: ChannelSeries.model_validate(v) for k, v in raw_map.items()}
            else:
                full_series = detail.series

            summaries, alerts = evaluate_fn(full_series, thresholds)  # type: ignore[operator]
            detail.thresholds = thresholds
            detail.rule_summaries = summaries
            detail.alerts = alerts
            detail.metadata.alert_count = len(alerts)
            self._upsert_in_conn(conn, detail, full_series=full_series)
            return detail

    def update_evaluations(
        self,
        flight_id: str,
        thresholds: RuleThresholds,
        summaries: list[RuleEvaluationSummary],
        alerts: list[AnomalyAlert],
    ) -> FlightDetailResponse | None:
        """Update stored thresholds and alerts atomically inside one SQLite transaction."""
        with closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT detail_json, full_series_json FROM flights WHERE flight_id = ?",
                (flight_id,),
            ).fetchone()
            if row is None:
                return None
            detail = FlightDetailResponse.model_validate_json(row["detail_json"])
            full_series: dict[str, ChannelSeries] | None = None
            if row["full_series_json"]:
                raw_map = json.loads(row["full_series_json"])
                full_series = {k: ChannelSeries.model_validate(v) for k, v in raw_map.items()}
            detail.thresholds = thresholds
            detail.rule_summaries = summaries
            detail.alerts = alerts
            detail.metadata.alert_count = len(alerts)
            self._upsert_in_conn(conn, detail, full_series=full_series)
            return detail

    def delete_flight(self, flight_id: str) -> bool:
        """Delete a stored flight record; returns True if a row was removed."""
        with closing(self._connect()) as conn, conn:
            cur = conn.execute("DELETE FROM flights WHERE flight_id = ?", (flight_id,))
            return cur.rowcount > 0
