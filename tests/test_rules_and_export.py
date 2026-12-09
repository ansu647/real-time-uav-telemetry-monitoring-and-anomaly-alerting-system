"""Tests for explainable anomaly rules (normal, boundary, absent) and safe CSV export."""

from __future__ import annotations

import csv
import io

import pytest

from backend.app.exporter import export_channels_to_csv, sanitize_csv_cell
from backend.app.models import ChannelSeries, RuleThresholds
from backend.app.rules import evaluate_anomaly_rules


def _make_series(channel_id: str, unit: str, t_sec: list[float], values: list[float]) -> ChannelSeries:
    return ChannelSeries(
        channel_id=channel_id,
        label=channel_id,
        unit=unit,
        source_topic="test_topic",
        source_unit=unit,
        t_sec=t_sec,
        values=values,
        interpolated=False,
        is_derived=False,
        downsampled=False,
        original_count=len(t_sec),
    )


def test_rules_distinguish_not_available_from_ok_and_alert() -> None:
    summaries, alerts = evaluate_anomaly_rules({}, RuleThresholds())
    assert len(summaries) == 4
    assert all(s.status == "not_available" for s in summaries)
    assert alerts == []


def test_low_battery_boundary_and_alert() -> None:
    thresholds = RuleThresholds(low_battery_voltage_v=14.4)
    # Exact boundary 14.4 V must NOT alert; 14.39 V MUST alert
    series_ok = {
        "battery_voltage_v": _make_series("battery_voltage_v", "V", [0.0, 1.0], [15.0, 14.4])
    }
    summaries_ok, alerts_ok = evaluate_anomaly_rules(series_ok, thresholds)
    bat_summary_ok = next(s for s in summaries_ok if s.rule_id == "low_battery_voltage")
    assert bat_summary_ok.status == "ok"
    assert alerts_ok == []

    series_alert = {
        "battery_voltage_v": _make_series("battery_voltage_v", "V", [0.0, 1.0], [14.4, 14.39])
    }
    summaries_alert, alerts = evaluate_anomaly_rules(series_alert, thresholds)
    bat_summary_alert = next(s for s in summaries_alert if s.rule_id == "low_battery_voltage")
    assert bat_summary_alert.status == "alert"
    assert len(alerts) == 1
    assert alerts[0].observed_value == pytest.approx(14.39, abs=1e-3)
    assert alerts[0].threshold_value == pytest.approx(14.4, abs=1e-3)


def test_gps_gap_boundary_and_alert() -> None:
    thresholds = RuleThresholds(gps_gap_max_sec=1.0)
    # Gap of exact 1.0s is ok; gap of 1.5s alerts
    series_ok = {"gps_altitude_m": _make_series("gps_altitude_m", "m", [0.0, 1.0], [100.0, 100.5])}
    summaries_ok, alerts_ok = evaluate_anomaly_rules(series_ok, thresholds)
    assert next(s for s in summaries_ok if s.rule_id == "gps_update_gap").status == "ok"
    assert alerts_ok == []

    series_gap = {
        "gps_altitude_m": _make_series("gps_altitude_m", "m", [0.0, 1.0, 2.5], [100.0, 100.5, 101.0])
    }
    summaries_gap, alerts_gap = evaluate_anomaly_rules(series_gap, thresholds)
    assert next(s for s in summaries_gap if s.rule_id == "gps_update_gap").status == "alert"
    assert len(alerts_gap) == 1
    assert alerts_gap[0].t_sec == pytest.approx(2.5, abs=1e-3)
    assert alerts_gap[0].observed_value == pytest.approx(1.5, abs=1e-3)


def test_rate_rules_normal_boundary_and_negative_spike() -> None:
    thresholds = RuleThresholds(max_alt_rate_mps=5.0, max_speed_rate_mps2=8.0)
    series = {
        "alt_rate_mps": _make_series("alt_rate_mps", "m/s", [1.0, 4.0], [5.0, -6.5]),
        "speed_rate_mps2": _make_series("speed_rate_mps2", "m/s^2", [1.0, 4.0], [-8.0, 8.1]),
    }
    summaries, alerts = evaluate_anomaly_rules(series, thresholds)
    alt_sum = next(s for s in summaries if s.rule_id == "excessive_alt_rate")
    spd_sum = next(s for s in summaries if s.rule_id == "excessive_speed_rate")
    assert alt_sum.status == "alert"
    assert spd_sum.status == "alert"
    assert len(alerts) == 2
    assert {a.observed_value for a in alerts} == {-6.5, 8.1}


def test_csv_export_native_timestamps_and_formula_injection_protection() -> None:
    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert sanitize_csv_cell("-10+1") == "'-10+1"
    assert sanitize_csv_cell("@evil") == "'@evil"
    assert sanitize_csv_cell("\n=EVIL") == "'\n=EVIL"
    assert sanitize_csv_cell("normal_flight.ulg") == "normal_flight.ulg"

    series_map = {
        "altitude_m": _make_series("altitude_m", "m", [0.0, 1.0], [1.2, 3.4]),
        "battery_voltage_v": _make_series("battery_voltage_v", "V", [0.5], [15.8]),
    }
    csv_text = export_channels_to_csv(
        series_map,
        ["altitude_m", "altitude_m", "battery_voltage_v"],
        flight_name="=EVIL_NAME.ulg",
    )
    rows = list(csv.reader(io.StringIO(csv_text)))
    assert rows[0] == ["flight_name", "t_sec", "interpolated", "altitude_m (m)", "battery_voltage_v (V)"]
    # 3 distinct native timestamps: 0.0, 0.5, 1.0 — never interpolated or zipped
    assert len(rows) == 4
    assert rows[1][0] == "'=EVIL_NAME.ulg"
    assert rows[1][1] == "0.000000"
    assert rows[1][3] == "1.200000"
    assert rows[1][4] == ""
    assert rows[2][1] == "0.500000"
    assert rows[2][3] == ""
    assert rows[2][4] == "15.800000"


def test_alert_coalescing_escalates_to_critical_within_window() -> None:
    thresholds = RuleThresholds(low_battery_voltage_v=14.4)
    # 14.0V at t=1.0 -> warning; 13.4V at t=1.5 (within 2s window, < 14.4 - 0.8 = 13.6) -> critical escalation
    series = {
        "battery_voltage_v": _make_series(
            "battery_voltage_v", "V", [0.5, 1.0, 1.5, 2.0], [15.0, 14.0, 13.4, 13.3]
        )
    }
    summaries, alerts = evaluate_anomaly_rules(series, thresholds)
    assert summaries[0].status == "alert"
    assert [a.severity for a in alerts] == ["warning", "critical"]
    assert alerts[1].t_sec == pytest.approx(1.5, abs=1e-3)
