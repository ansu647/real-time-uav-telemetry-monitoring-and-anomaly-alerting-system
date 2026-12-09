"""Pure PX4 ULog (.ulg) parser with unit conversions and timestamp integrity checks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from pyulog import ULog

from .models import (
    ChannelAvailability,
    ChannelSeries,
    TopicInfo,
)

ULOG_MAGIC_HEADER = b"ULog\x01\x12\x35"
MAX_CHART_POINTS = 3000
MIN_DT_SEC = 1e-3


class InvalidULogError(ValueError):
    """Raised when an uploaded or opened file is not a valid ULog file."""


@dataclass
class ParsedULogData:
    """Intermediate parsed representation keeping raw/topic metadata separate from rules."""

    file_name: str
    hardware_name: str | None
    firmware_branch: str | None
    os_name: str | None
    is_simulated: bool | None
    duration_sec: float
    data_span_sec: float
    topics: list[TopicInfo]
    channels: list[ChannelAvailability]
    series: dict[str, ChannelSeries]
    full_series: dict[str, ChannelSeries]
    non_monotonic_total: int
    telemetry_notes: list[str]


def validate_ulog_bytes(data: bytes, filename: str, max_bytes: int) -> None:
    """Validate file extension, byte size, and ULog magic header bytes."""
    if not filename.lower().endswith(".ulg"):
        raise InvalidULogError("Unsupported file extension. Only PX4 .ulg files are accepted.")
    if len(data) == 0:
        raise InvalidULogError("Uploaded .ulg file is empty.")
    if len(data) > max_bytes:
        limit_mb = max_bytes / (1024 * 1024)
        raise InvalidULogError(f"File exceeds maximum allowed upload size of {limit_mb:.1f} MB.")
    if len(data) < len(ULOG_MAGIC_HEADER) or data[: len(ULOG_MAGIC_HEADER)] != ULOG_MAGIC_HEADER:
        raise InvalidULogError(
            "Invalid ULog file signature. Expected PX4 ULog header bytes (ULog\\x01\\x12\\x35)."
        )


def _enforce_monotonic_timestamps(
    timestamps_us: np.ndarray,
    start_us: int,
) -> tuple[np.ndarray, np.ndarray, int]:
    """Convert uint64 microsecond timestamps to monotonic elapsed seconds.

    Returns (valid_indices, t_sec, dropped_count).
    Any record with timestamp <= previous valid timestamp is dropped to avoid
    zero or negative time deltas during rate calculations.
    """
    if len(timestamps_us) == 0:
        return np.array([], dtype=int), np.array([], dtype=float), 0

    ts_int = timestamps_us.astype(np.int64, copy=False)
    keep_indices: list[int] = [0]
    last_ts = int(ts_int[0])
    dropped = 0
    for idx in range(1, len(ts_int)):
        cur = int(ts_int[idx])
        if cur > last_ts:
            keep_indices.append(idx)
            last_ts = cur
        else:
            dropped += 1

    idx_arr = np.asarray(keep_indices, dtype=int)
    t_sec = (ts_int[idx_arr] - int(start_us)) / 1_000_000.0
    return idx_arr, t_sec.astype(np.float64), dropped


def _downsample_uniform_stride(
    t_sec: np.ndarray,
    values: np.ndarray,
    max_points: int = MAX_CHART_POINTS,
) -> tuple[list[float], list[float], bool]:
    """Uniformly decimate very dense topics for responsive UI plotting when needed.

    Preserves exact native timestamp-value pairs without interpolation.
    """
    n = len(t_sec)
    if n <= max_points:
        return (
            [round(float(x), 6) for x in t_sec],
            [float(y) for y in values],
            False,
        )
    indices = np.linspace(0, n - 1, num=max_points, dtype=int)
    indices = np.unique(indices)
    return (
        [round(float(x), 6) for x in t_sec[indices]],
        [float(y) for y in values[indices]],
        True,
    )


def _compute_rate_from_elapsed_time(
    t_sec: np.ndarray,
    values: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute derivative d(value)/dt using actual elapsed time dt, never row count."""
    if len(t_sec) < 2:
        return np.array([], dtype=float), np.array([], dtype=float)
    dt = np.diff(t_sec)
    dv = np.diff(values)
    valid = dt >= MIN_DT_SEC
    if not np.any(valid):
        return np.array([], dtype=float), np.array([], dtype=float)
    rate_t = t_sec[1:][valid]
    rate_v = dv[valid] / dt[valid]
    return rate_t, rate_v


def _quaternion_to_euler_deg(
    q0: np.ndarray,
    q1: np.ndarray,
    q2: np.ndarray,
    q3: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convert Hamilton quaternions (w, x, y, z) to aerospace ZYX roll, pitch, yaw in degrees."""
    norm = np.sqrt(q0 * q0 + q1 * q1 + q2 * q2 + q3 * q3)
    safe_norm = np.where(norm > 1e-12, norm, 1.0)
    w = q0 / safe_norm
    x = q1 / safe_norm
    y = q2 / safe_norm
    z = q3 / safe_norm

    sinr_cosp = 2.0 * (w * x + y * z)
    cosr_cosp = 1.0 - 2.0 * (x * x + y * y)
    roll = np.arctan2(sinr_cosp, cosr_cosp)

    sinp = 2.0 * (w * y - z * x)
    pitch = np.arcsin(np.clip(sinp, -1.0, 1.0))

    siny_cosp = 2.0 * (w * z + x * y)
    cosy_cosp = 1.0 - 2.0 * (y * y + z * z)
    yaw = np.arctan2(siny_cosp, cosy_cosp)

    rad_to_deg = 180.0 / math.pi
    return roll * rad_to_deg, pitch * rad_to_deg, yaw * rad_to_deg


def _pick_primary_topic(ulog: ULog, topic_name: str) -> Any | None:
    """Select the lowest multi_id instance for a topic if present."""
    matches = [d for d in ulog.data_list if d.name == topic_name]
    if not matches:
        return None
    matches.sort(key=lambda d: d.multi_id)
    return matches[0]


def _filter_finite(
    t_sec: np.ndarray,
    values: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    mask = np.isfinite(t_sec) & np.isfinite(values)
    return t_sec[mask], values[mask]


def parse_ulog_file(file_path: Path, display_name: str | None = None) -> ParsedULogData:
    """Parse a .ulg file with pyulog, enforcing timestamp monotonicity and unit clarity."""
    try:
        ulog = ULog(str(file_path))
    except Exception as exc:  # pragma: no cover - defensive wrapper around pyulog binary parsing
        raise InvalidULogError("Unable to parse file as a valid PX4 ULog binary.") from exc

    if not ulog.data_list:
        raise InvalidULogError("ULog file contains no telemetry topic datasets.")

    try:
        return _extract_parsed_ulog(ulog, file_path, display_name)
    except InvalidULogError:
        raise
    except Exception as exc:  # pragma: no cover - guards against malformed topic payloads
        raise InvalidULogError("Malformed telemetry topic payload inside ULog file.") from exc


def _extract_parsed_ulog(
    ulog: ULog,
    file_path: Path,
    display_name: str | None = None,
) -> ParsedULogData:
    start_us = int(ulog.start_timestamp)
    last_us = int(ulog.last_timestamp)
    duration_sec = max(0.0, (last_us - start_us) / 1_000_000.0)

    msg_info = ulog.msg_info_dict or {}
    hardware_name = str(msg_info.get("ver_hw")) if msg_info.get("ver_hw") else None
    firmware_branch = str(msg_info.get("ver_sw_branch")) if msg_info.get("ver_sw_branch") else None
    os_name = str(msg_info.get("sys_os_name")) if msg_info.get("sys_os_name") else None
    is_simulated: bool | None = None
    if hardware_name:
        is_simulated = "SITL" in hardware_name.upper() or "SIM" in hardware_name.upper()

    topics_info: list[TopicInfo] = []
    topic_clean_cache: dict[tuple[str, int], tuple[np.ndarray, np.ndarray]] = {}
    non_monotonic_total = 0
    max_observed_t = 0.0

    for dataset in ulog.data_list:
        raw_ts = np.asarray(dataset.data.get("timestamp", []))
        valid_idx, t_sec, dropped = _enforce_monotonic_timestamps(raw_ts, start_us)
        non_monotonic_total += dropped
        topic_clean_cache[(dataset.name, dataset.multi_id)] = (valid_idx, t_sec)

        rate_hz: float | None = None
        topic_dur = 0.0
        if len(t_sec) >= 2:
            dt = np.diff(t_sec)
            med_dt = float(np.median(dt))
            if med_dt > 0:
                rate_hz = round(1.0 / med_dt, 2)
            topic_dur = round(float(t_sec[-1] - t_sec[0]), 3)
        if len(t_sec) >= 1:
            max_observed_t = max(max_observed_t, float(t_sec[-1]))

        topics_info.append(
            TopicInfo(
                name=dataset.name,
                multi_id=dataset.multi_id,
                sample_count=len(t_sec),
                sampling_rate_hz=rate_hz,
                duration_sec=topic_dur,
                fields=[k for k in dataset.data if k != "timestamp"],
                non_monotonic_dropped=dropped,
            )
        )

    topics_info.sort(key=lambda t: (t.name, t.multi_id))
    channels: list[ChannelAvailability] = []
    series: dict[str, ChannelSeries] = {}
    full_series: dict[str, ChannelSeries] = {}
    telemetry_notes: list[str] = [
        "Each telemetry channel preserves its own PX4 topic timestamp array (no cross-topic row zipping).",
        f"Timestamps normalized to elapsed seconds from ULog start_timestamp ({start_us} us).",
    ]
    if non_monotonic_total > 0:
        telemetry_notes.append(
            f"Dropped {non_monotonic_total} non-monotonic or duplicate timestamp samples across topics."
        )

    def register_channel(
        channel_id: str,
        label: str,
        unit: str,
        source_topic: str | None,
        source_unit: str | None,
        t_arr: np.ndarray | None,
        val_arr: np.ndarray | None,
        is_derived: bool = False,
        notes: str = "",
    ) -> None:
        if t_arr is not None and val_arr is not None and len(t_arr) > 0:
            clean_t, clean_v = _filter_finite(t_arr, val_arr)
            if len(clean_t) > 0 and source_topic and source_unit:
                ds_t, ds_v, downsampled = _downsample_uniform_stride(clean_t, clean_v)
                full_t = [round(float(x), 6) for x in clean_t]
                full_v = [float(y) for y in clean_v]
                channels.append(
                    ChannelAvailability(
                        channel_id=channel_id,
                        label=label,
                        unit=unit,
                        source_topic=source_topic,
                        source_unit=source_unit,
                        available=True,
                        sample_count=len(clean_t),
                        interpolated=False,
                        is_derived=is_derived,
                        notes=notes,
                    )
                )
                full_series[channel_id] = ChannelSeries(
                    channel_id=channel_id,
                    label=label,
                    unit=unit,
                    source_topic=source_topic,
                    source_unit=source_unit,
                    t_sec=full_t,
                    values=full_v,
                    interpolated=False,
                    is_derived=is_derived,
                    downsampled=False,
                    original_count=len(clean_t),
                )
                series[channel_id] = ChannelSeries(
                    channel_id=channel_id,
                    label=label,
                    unit=unit,
                    source_topic=source_topic,
                    source_unit=source_unit,
                    t_sec=ds_t,
                    values=ds_v,
                    interpolated=False,
                    is_derived=is_derived,
                    downsampled=downsampled,
                    original_count=len(clean_t),
                )
                return

        channels.append(
            ChannelAvailability(
                channel_id=channel_id,
                label=label,
                unit=unit,
                source_topic=source_topic,
                source_unit=source_unit,
                available=False,
                sample_count=0,
                interpolated=False,
                is_derived=is_derived,
                notes=notes or "Topic or field not present in this ULog file.",
            )
        )

    # 1. Local Position: Altitude (-z) and Ground Speed (hypot(vx, vy)) + derived rates
    local_pos = _pick_primary_topic(ulog, "vehicle_local_position")
    if local_pos is not None and "z" in local_pos.data:
        idx, t_lp = topic_clean_cache[(local_pos.name, local_pos.multi_id)]
        z_raw = np.asarray(local_pos.data["z"], dtype=np.float64)[idx]
        alt_m = -z_raw  # PX4 NED z is down; negate for local Up altitude in meters.
        register_channel(
            "altitude_m",
            "Local Altitude (Up)",
            "m",
            "vehicle_local_position.z",
            "m (NED Down)",
            t_lp,
            alt_m,
            notes="Converted from PX4 NED Down z via altitude = -z.",
        )
        alt_clean_t, alt_clean_v = _filter_finite(t_lp, alt_m)
        alt_rate_t, alt_rate_v = _compute_rate_from_elapsed_time(alt_clean_t, alt_clean_v)
        register_channel(
            "alt_rate_mps",
            "Vertical Speed (dAlt/dt)",
            "m/s",
            "vehicle_local_position.z",
            "m / s (derived)",
            alt_rate_t,
            alt_rate_v,
            is_derived=True,
            notes="Derived using elapsed dt between consecutive monotonic timestamps.",
        )
    else:
        register_channel("altitude_m", "Local Altitude (Up)", "m", None, None, None, None)
        register_channel(
            "alt_rate_mps", "Vertical Speed (dAlt/dt)", "m/s", None, None, None, None, is_derived=True
        )

    # Ground Speed: prefer vehicle_local_position (vx, vy), fallback to GPS vel_m_s
    gps_topic = _pick_primary_topic(ulog, "vehicle_gps_position") or _pick_primary_topic(
        ulog, "sensor_gps"
    )
    if local_pos is not None and "vx" in local_pos.data and "vy" in local_pos.data:
        idx, t_lp = topic_clean_cache[(local_pos.name, local_pos.multi_id)]
        vx = np.asarray(local_pos.data["vx"], dtype=np.float64)[idx]
        vy = np.asarray(local_pos.data["vy"], dtype=np.float64)[idx]
        speed = np.hypot(vx, vy)
        register_channel(
            "ground_speed_mps",
            "Ground Speed",
            "m/s",
            "vehicle_local_position.vx,vy",
            "m/s",
            t_lp,
            speed,
            notes="Horizontal magnitude hypot(vx, vy).",
        )
        spd_clean_t, spd_clean_v = _filter_finite(t_lp, speed)
        spd_rate_t, spd_rate_v = _compute_rate_from_elapsed_time(spd_clean_t, spd_clean_v)
        register_channel(
            "speed_rate_mps2",
            "Ground Speed Rate (dSpeed/dt)",
            "m/s^2",
            "vehicle_local_position.vx,vy",
            "m/s^2 (derived)",
            spd_rate_t,
            spd_rate_v,
            is_derived=True,
            notes="Derived using elapsed dt between consecutive monotonic timestamps.",
        )
    elif gps_topic is not None and "vel_m_s" in gps_topic.data:
        idx, t_gps = topic_clean_cache[(gps_topic.name, gps_topic.multi_id)]
        vel = np.asarray(gps_topic.data["vel_m_s"], dtype=np.float64)[idx]
        register_channel(
            "ground_speed_mps",
            "Ground Speed (GPS)",
            "m/s",
            f"{gps_topic.name}.vel_m_s",
            "m/s",
            t_gps,
            vel,
        )
        vel_clean_t, vel_clean_v = _filter_finite(t_gps, vel)
        spd_rate_t, spd_rate_v = _compute_rate_from_elapsed_time(vel_clean_t, vel_clean_v)
        register_channel(
            "speed_rate_mps2",
            "Ground Speed Rate (dSpeed/dt)",
            "m/s^2",
            f"{gps_topic.name}.vel_m_s",
            "m/s^2 (derived)",
            spd_rate_t,
            spd_rate_v,
            is_derived=True,
        )
    else:
        register_channel("ground_speed_mps", "Ground Speed", "m/s", None, None, None, None)
        register_channel(
            "speed_rate_mps2",
            "Ground Speed Rate (dSpeed/dt)",
            "m/s^2",
            None,
            None,
            None,
            None,
            is_derived=True,
        )

    # 2. Battery Voltage & Current
    bat_topic = _pick_primary_topic(ulog, "battery_status")
    if bat_topic is not None and "voltage_v" in bat_topic.data:
        idx, t_bat = topic_clean_cache[(bat_topic.name, bat_topic.multi_id)]
        voltage = np.asarray(bat_topic.data["voltage_v"], dtype=np.float64)[idx]
        connected_mask = np.ones(len(voltage), dtype=bool)
        if "connected" in bat_topic.data:
            connected = np.asarray(bat_topic.data["connected"], dtype=np.float64)[idx]
            connected_mask = connected > 0
        valid_bat = connected_mask & (voltage > 0.1)
        bat_note = (
            f"Selected battery_status instance multi_id={bat_topic.multi_id}."
            if any(d.name == "battery_status" and d.multi_id != bat_topic.multi_id for d in ulog.data_list)
            else ""
        )
        register_channel(
            "battery_voltage_v",
            "Battery Voltage",
            "V",
            f"battery_status[{bat_topic.multi_id}].voltage_v",
            "V",
            t_bat[valid_bat],
            voltage[valid_bat],
            notes=bat_note,
        )
        if "current_a" in bat_topic.data:
            current = np.asarray(bat_topic.data["current_a"], dtype=np.float64)[idx]
            register_channel(
                "battery_current_a",
                "Battery Current",
                "A",
                f"battery_status[{bat_topic.multi_id}].current_a",
                "A",
                t_bat[valid_bat],
                current[valid_bat],
            )
    else:
        register_channel("battery_voltage_v", "Battery Voltage", "V", None, None, None, None)
        register_channel("battery_current_a", "Battery Current", "A", None, None, None, None)

    # 3. Vehicle Attitude (Quaternion -> Euler Roll, Pitch, Yaw in degrees)
    att_topic = _pick_primary_topic(ulog, "vehicle_attitude")
    if att_topic is not None and all(f"q[{i}]" in att_topic.data for i in range(4)):
        idx, t_att = topic_clean_cache[(att_topic.name, att_topic.multi_id)]
        q0 = np.asarray(att_topic.data["q[0]"], dtype=np.float64)[idx]
        q1 = np.asarray(att_topic.data["q[1]"], dtype=np.float64)[idx]
        q2 = np.asarray(att_topic.data["q[2]"], dtype=np.float64)[idx]
        q3 = np.asarray(att_topic.data["q[3]"], dtype=np.float64)[idx]
        roll_deg, pitch_deg, yaw_deg = _quaternion_to_euler_deg(q0, q1, q2, q3)
        register_channel(
            "roll_deg",
            "Roll Angle",
            "deg",
            "vehicle_attitude.q[0..3]",
            "quaternion",
            t_att,
            roll_deg,
            is_derived=True,
            notes="Converted from quaternion to ZYX Euler degrees.",
        )
        register_channel(
            "pitch_deg",
            "Pitch Angle",
            "deg",
            "vehicle_attitude.q[0..3]",
            "quaternion",
            t_att,
            pitch_deg,
            is_derived=True,
            notes="Converted from quaternion to ZYX Euler degrees.",
        )
        register_channel(
            "yaw_deg",
            "Yaw Angle",
            "deg",
            "vehicle_attitude.q[0..3]",
            "quaternion",
            t_att,
            yaw_deg,
            is_derived=True,
            notes="Converted from quaternion to ZYX Euler degrees.",
        )
    else:
        register_channel("roll_deg", "Roll Angle", "deg", None, None, None, None, is_derived=True)
        register_channel("pitch_deg", "Pitch Angle", "deg", None, None, None, None, is_derived=True)
        register_channel("yaw_deg", "Yaw Angle", "deg", None, None, None, None, is_derived=True)

    # 4. GPS Channels (supporting modern deg/m and legacy 1e-7 deg / mm fields)
    if gps_topic is not None:
        idx, t_gps = topic_clean_cache[(gps_topic.name, gps_topic.multi_id)]
        if "altitude_msl_m" in gps_topic.data:
            gps_alt = np.asarray(gps_topic.data["altitude_msl_m"], dtype=np.float64)[idx]
            gps_alt_src = f"{gps_topic.name}.altitude_msl_m"
            gps_alt_unit = "m (MSL)"
        elif "alt" in gps_topic.data:
            gps_alt = np.asarray(gps_topic.data["alt"], dtype=np.float64)[idx] * 1e-3
            gps_alt_src = f"{gps_topic.name}.alt"
            gps_alt_unit = "mm (scaled * 1e-3)"
        else:
            gps_alt = None
            gps_alt_src = None
            gps_alt_unit = None

        register_channel(
            "gps_altitude_m",
            "GPS Altitude (MSL)",
            "m",
            gps_alt_src,
            gps_alt_unit,
            t_gps if gps_alt is not None else None,
            gps_alt,
        )

        if "satellites_used" in gps_topic.data:
            sats = np.asarray(gps_topic.data["satellites_used"], dtype=np.float64)[idx]
            register_channel(
                "gps_satellites",
                "GPS Satellites Used",
                "count",
                f"{gps_topic.name}.satellites_used",
                "count",
                t_gps,
                sats,
            )
        else:
            register_channel("gps_satellites", "GPS Satellites Used", "count", None, None, None, None)

        if "fix_type" in gps_topic.data:
            fix = np.asarray(gps_topic.data["fix_type"], dtype=np.float64)[idx]
            register_channel(
                "gps_fix_type",
                "GPS Fix Type",
                "enum",
                f"{gps_topic.name}.fix_type",
                "enum (0=no fix, 2=2D, 3=3D)",
                t_gps,
                fix,
            )

        if "latitude_deg" in gps_topic.data and "longitude_deg" in gps_topic.data:
            lat = np.asarray(gps_topic.data["latitude_deg"], dtype=np.float64)[idx]
            lon = np.asarray(gps_topic.data["longitude_deg"], dtype=np.float64)[idx]
            register_channel(
                "gps_lat_deg",
                "GPS Latitude",
                "deg",
                f"{gps_topic.name}.latitude_deg",
                "deg",
                t_gps,
                lat,
            )
            register_channel(
                "gps_lon_deg",
                "GPS Longitude",
                "deg",
                f"{gps_topic.name}.longitude_deg",
                "deg",
                t_gps,
                lon,
            )
        elif "lat" in gps_topic.data and "lon" in gps_topic.data:
            lat = np.asarray(gps_topic.data["lat"], dtype=np.float64)[idx] * 1e-7
            lon = np.asarray(gps_topic.data["lon"], dtype=np.float64)[idx] * 1e-7
            register_channel(
                "gps_lat_deg",
                "GPS Latitude",
                "deg",
                f"{gps_topic.name}.lat",
                "1e-7 deg (scaled * 1e-7)",
                t_gps,
                lat,
            )
            register_channel(
                "gps_lon_deg",
                "GPS Longitude",
                "deg",
                f"{gps_topic.name}.lon",
                "1e-7 deg (scaled * 1e-7)",
                t_gps,
                lon,
            )
    else:
        register_channel("gps_altitude_m", "GPS Altitude (MSL)", "m", None, None, None, None)
        register_channel("gps_satellites", "GPS Satellites Used", "count", None, None, None, None)
        register_channel("gps_fix_type", "GPS Fix Type", "enum", None, None, None, None)
        register_channel("gps_lat_deg", "GPS Latitude", "deg", None, None, None, None)
        register_channel("gps_lon_deg", "GPS Longitude", "deg", None, None, None, None)

    data_span_sec = round(
        max((s.t_sec[-1] for s in full_series.values() if s.t_sec), default=max_observed_t),
        3,
    )

    return ParsedULogData(
        file_name=display_name or file_path.name,
        hardware_name=hardware_name,
        firmware_branch=firmware_branch,
        os_name=os_name,
        is_simulated=is_simulated,
        duration_sec=round(duration_sec, 3),
        data_span_sec=data_span_sec,
        topics=topics_info,
        channels=channels,
        series=series,
        full_series=full_series,
        non_monotonic_total=non_monotonic_total,
        telemetry_notes=telemetry_notes,
    )
