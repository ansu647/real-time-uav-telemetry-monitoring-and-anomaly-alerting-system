"""Tests for PX4 ULog parsing, unit conversions, missing topics, and timestamp integrity."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from backend.app.models import RuleThresholds
from backend.app.parser import InvalidULogError, parse_ulog_file, validate_ulog_bytes
from backend.app.rules import evaluate_anomaly_rules
from tests.conftest import ULOG_HEADER_MAGIC, _msg_packet, build_synthetic_ulog_bytes


def test_parse_valid_synthetic_ulog_and_unit_conversions(tmp_ulog_path: Path) -> None:
    parsed = parse_ulog_file(tmp_ulog_path)

    assert parsed.hardware_name == "PX4_SYNTHETIC_TEST"
    assert "altitude_m" in parsed.series
    assert "ground_speed_mps" in parsed.series
    assert "battery_voltage_v" in parsed.series
    assert "gps_lat_deg" in parsed.series
    assert "yaw_deg" in parsed.series

    # NED z = [0, -1.0, -8.0] -> altitude = [0.0, 1.0, 8.0]
    alt = parsed.series["altitude_m"].values
    assert alt == pytest.approx([0.0, 1.0, 8.0], abs=1e-5)

    # Derived vertical speed over actual elapsed dt: (1-0)/1.0 = 1.0, (8-1)/1.0 = 7.0
    alt_rate = parsed.series["alt_rate_mps"].values
    assert alt_rate == pytest.approx([1.0, 7.0], abs=1e-5)

    # Ground speed hypot(vx, vy): 0, 5.0, 15.0; rate = 5.0, 10.0 m/s^2
    speed = parsed.series["ground_speed_mps"].values
    assert speed == pytest.approx([0.0, 5.0, 15.0], abs=1e-5)
    assert parsed.series["speed_rate_mps2"].values == pytest.approx([5.0, 10.0], abs=1e-5)

    # Legacy 1e-7 deg and mm -> decimal deg and meters
    assert parsed.series["gps_lat_deg"].values[0] == pytest.approx(47.397742, abs=1e-6)
    assert parsed.series["gps_altitude_m"].values[0] == pytest.approx(488.0, abs=1e-3)

    # Quaternion [1,0,0,0] -> yaw 0 deg; [0.7071, 0, 0, 0.7071] -> yaw 90 deg
    assert parsed.series["yaw_deg"].values[0] == pytest.approx(0.0, abs=1e-3)
    assert parsed.series["yaw_deg"].values[1] == pytest.approx(90.0, abs=1e-2)

    # Native timestamps preserved independently per topic (not zipped by row index)
    assert len(parsed.series["battery_voltage_v"].t_sec) == 3
    assert len(parsed.series["yaw_deg"].t_sec) == 2
    assert parsed.series["battery_voltage_v"].t_sec[0] == pytest.approx(0.1, abs=1e-4)
    assert parsed.series["yaw_deg"].t_sec[0] == pytest.approx(0.05, abs=1e-4)


def test_parse_missing_optional_topics_does_not_fabricate(tmp_path: Path) -> None:
    log_path = tmp_path / "attitude_only.ulg"
    log_path.write_bytes(
        build_synthetic_ulog_bytes(
            include_battery=False,
            include_gps=False,
            include_local_pos=False,
            include_attitude=True,
        )
    )
    parsed = parse_ulog_file(log_path)

    avail = {c.channel_id: c.available for c in parsed.channels}
    assert avail["roll_deg"] is True
    assert avail["pitch_deg"] is True
    assert avail["yaw_deg"] is True
    assert avail["battery_voltage_v"] is False
    assert avail["altitude_m"] is False
    assert avail["gps_altitude_m"] is False
    assert "battery_voltage_v" not in parsed.series
    assert "altitude_m" not in parsed.series


def test_non_monotonic_timestamps_are_dropped(tmp_path: Path) -> None:
    log_path = tmp_path / "non_mono.ulg"
    log_path.write_bytes(
        build_synthetic_ulog_bytes(
            include_gps=False,
            include_local_pos=False,
            include_attitude=False,
            non_monotonic_battery=True,
        )
    )
    parsed = parse_ulog_file(log_path)
    assert parsed.non_monotonic_total == 2
    t_bat = parsed.series["battery_voltage_v"].t_sec
    assert all(t_bat[i] > t_bat[i - 1] for i in range(1, len(t_bat)))
    assert len(t_bat) == 3


def test_validate_rejects_invalid_extension_size_and_corrupt_bytes(tmp_path: Path) -> None:
    with pytest.raises(InvalidULogError, match="Unsupported file extension"):
        validate_ulog_bytes(b"ULog\x01\x12\x35" + b"\x00" * 20, "flight.csv", 1024 * 1024)

    with pytest.raises(InvalidULogError, match="empty"):
        validate_ulog_bytes(b"", "empty.ulg", 1024 * 1024)

    with pytest.raises(InvalidULogError, match="exceeds maximum"):
        validate_ulog_bytes(b"ULog\x01\x12\x35" + b"\x00" * 100, "big.ulg", 50)

    with pytest.raises(InvalidULogError, match="Invalid ULog file signature"):
        validate_ulog_bytes(b"NOT_A_ULOG_FILE", "corrupt.ulg", 1024 * 1024)

    bad_file = tmp_path / "truncated.ulg"
    bad_file.write_bytes(b"ULog\x01\x12\x35\x01\x00\x00")
    with pytest.raises(InvalidULogError):
        parse_ulog_file(bad_file)


def test_bundled_public_samples_parse_cleanly() -> None:
    sitl_path = Path("data_samples/px4_sitl_events_sample.ulg")
    cube_path = Path("data_samples/px4_cubeorange_sample.ulg")
    if sitl_path.exists():
        sitl = parse_ulog_file(sitl_path)
        assert sitl.is_simulated is True
        assert "battery_voltage_v" in sitl.series
        assert "gps_altitude_m" in sitl.series
    if cube_path.exists():
        cube = parse_ulog_file(cube_path)
        assert cube.is_simulated is False
        assert "battery_voltage_v" in cube.series
        assert "gps_lat_deg" in cube.series


def test_dense_topic_preserves_full_series_for_rules_while_decimating_chart_series(
    tmp_path: Path,
) -> None:
    start_us = 1_000_000
    n_samples = 4500  # Exceeds MAX_CHART_POINTS=3000; dt=0.05s (healthy 20Hz)
    parts = [
        ULOG_HEADER_MAGIC + struct.pack("<BQ", 1, start_us),
        _msg_packet("B", b"\x00" * 40),
        _msg_packet(
            "F",
            b"vehicle_gps_position:uint64_t timestamp;int32_t lat;int32_t lon;int32_t alt;uint8_t satellites_used;uint8_t fix_type;",
        ),
        _msg_packet("A", struct.pack("<BH", 0, 1) + b"vehicle_gps_position"),
    ]
    for i in range(n_samples):
        parts.append(
            _msg_packet("D", struct.pack("<HQiiiBB", 1, start_us + i * 50_000, 473977420, 85455940, 488000, 10, 3))
        )

    dense_path = tmp_path / "dense_gps.ulg"
    dense_path.write_bytes(b"".join(parts))
    parsed = parse_ulog_file(dense_path)

    # Chart series is decimated to <= 3000, while full_series retains all 4500 native samples
    assert len(parsed.series["gps_altitude_m"].t_sec) == 3000
    assert parsed.series["gps_altitude_m"].downsampled is True
    assert len(parsed.full_series["gps_altitude_m"].t_sec) == 4500

    # Evaluating against full_series with tight 0.08s gap limit must report 0 false GPS gaps
    summaries, alerts = evaluate_anomaly_rules(
        parsed.full_series, RuleThresholds(gps_gap_max_sec=0.08)
    )
    gps_summary = next(s for s in summaries if s.rule_id == "gps_update_gap")
    assert gps_summary.status == "ok"
    assert alerts == []
