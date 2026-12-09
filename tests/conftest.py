"""Shared pytest fixtures including a compact valid ULog binary builder."""

from __future__ import annotations

import struct
from collections.abc import Iterable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app

ULOG_HEADER_MAGIC = b"ULog\x01\x12\x35"


def _msg_packet(msg_type: str, payload: bytes) -> bytes:
    return struct.pack("<HB", len(payload), ord(msg_type)) + payload


def build_synthetic_ulog_bytes(
    *,
    start_us: int = 1_000_000,
    include_battery: bool = True,
    include_gps: bool = True,
    include_local_pos: bool = True,
    include_attitude: bool = True,
    non_monotonic_battery: bool = False,
) -> bytes:
    """Build a small, valid ULog v1 binary payload readable by pyulog.ULog."""
    parts: list[bytes] = [
        ULOG_HEADER_MAGIC + struct.pack("<BQ", 1, start_us),
        # Flag bits message ('B'): 8 bytes compat + 8 bytes incompat + 24 bytes app_flags = 40 bytes
        _msg_packet("B", b"\x00" * 40),
        # Info message ('I'): ver_hw = PX4_SYNTHETIC_TEST
        _msg_packet("I", struct.pack("<B", len("char[18] ver_hw")) + b"char[18] ver_hw" + b"PX4_SYNTHETIC_TEST"),
    ]

    format_msgs: list[bytes] = []
    add_msgs: list[bytes] = []
    data_msgs: list[bytes] = []
    next_msg_id = 1

    if include_battery:
        format_msgs.append(
            _msg_packet("F", b"battery_status:uint64_t timestamp;float voltage_v;float current_a;int8_t connected;")
        )
        bat_id = next_msg_id
        next_msg_id += 1
        add_msgs.append(_msg_packet("A", struct.pack("<BH", 0, bat_id) + b"battery_status"))
        bat_rows: list[tuple[int, float, float, int]] = [
            (start_us + 100_000, 16.0, 4.0, 1),
            (start_us + 1_100_000, 15.1, 5.2, 1),
            (start_us + 2_100_000, 14.2, 6.1, 1),
        ]
        if non_monotonic_battery:
            # Insert a non-monotonic (backwards) timestamp and a duplicate timestamp
            bat_rows.insert(2, (start_us + 900_000, 15.5, 4.5, 1))
            bat_rows.insert(3, (start_us + 1_100_000, 15.0, 4.8, 1))
        for ts, v, cur, conn in bat_rows:
            data_msgs.append(_msg_packet("D", struct.pack("<HQffb", bat_id, ts, v, cur, conn)))

    if include_local_pos:
        format_msgs.append(
            _msg_packet("F", b"vehicle_local_position:uint64_t timestamp;float z;float vx;float vy;")
        )
        lp_id = next_msg_id
        next_msg_id += 1
        add_msgs.append(_msg_packet("A", struct.pack("<BH", 0, lp_id) + b"vehicle_local_position"))
        # NED z: 0 -> -1.0 -> -8.0 (altitude 0 -> 1.0 -> 8.0, rate = 7.0 m/s over 1s!)
        lp_rows = [
            (start_us + 0, 0.0, 0.0, 0.0),
            (start_us + 1_000_000, -1.0, 3.0, 4.0),  # speed = 5.0 m/s
            (start_us + 2_000_000, -8.0, 12.0, 9.0),  # speed = 15.0 m/s -> dSpeed/dt = 10 m/s^2
        ]
        for ts, z, vx, vy in lp_rows:
            data_msgs.append(_msg_packet("D", struct.pack("<HQfff", lp_id, ts, z, vx, vy)))

    if include_gps:
        # Legacy int32 lat/lon (1e-7 deg) and alt (mm) to verify explicit unit scaling
        format_msgs.append(
            _msg_packet(
                "F",
                b"vehicle_gps_position:uint64_t timestamp;int32_t lat;int32_t lon;int32_t alt;uint8_t satellites_used;uint8_t fix_type;",
            )
        )
        gps_id = next_msg_id
        next_msg_id += 1
        add_msgs.append(_msg_packet("A", struct.pack("<BH", 0, gps_id) + b"vehicle_gps_position"))
        gps_rows = [
            (start_us + 200_000, 473977420, 85455940, 488000, 10, 3),
            (start_us + 500_000, 473977430, 85455950, 489500, 11, 3),
            # 2.5s gap -> exceeds default 1.0s GPS gap threshold
            (start_us + 3_000_000, 473977450, 85455980, 491000, 9, 3),
        ]
        for ts, lat, lon, alt, sats, fix in gps_rows:
            data_msgs.append(_msg_packet("D", struct.pack("<HQiiiBB", gps_id, ts, lat, lon, alt, sats, fix)))

    if include_attitude:
        format_msgs.append(_msg_packet("F", b"vehicle_attitude:uint64_t timestamp;float[4] q;"))
        att_id = next_msg_id
        next_msg_id += 1
        add_msgs.append(_msg_packet("A", struct.pack("<BH", 0, att_id) + b"vehicle_attitude"))
        # Identity quaternion -> roll=0, pitch=0, yaw=0; plus 90 deg yaw quaternion
        att_rows: Iterable[tuple[int, float, float, float, float]] = [
            (start_us + 50_000, 1.0, 0.0, 0.0, 0.0),
            (start_us + 1_050_000, 0.70710678, 0.0, 0.0, 0.70710678),
        ]
        for ts, q0, q1, q2, q3 in att_rows:
            data_msgs.append(_msg_packet("D", struct.pack("<HQffff", att_id, ts, q0, q1, q2, q3)))

    return b"".join(parts + format_msgs + add_msgs + data_msgs)


@pytest.fixture()
def tmp_ulog_path(tmp_path: Path) -> Path:
    path = tmp_path / "synthetic_full.ulg"
    path.write_bytes(build_synthetic_ulog_bytes())
    return path


@pytest.fixture()
def api_client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "test_telemetry.db"
    app = create_app(db_path=db_file)
    return TestClient(app)
