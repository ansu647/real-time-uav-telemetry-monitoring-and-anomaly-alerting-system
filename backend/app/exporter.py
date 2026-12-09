"""CSV export utilities with formula-injection neutralization and native timestamp integrity."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable

from .models import ChannelSeries

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection while preserving plain numeric values."""
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    stripped = text.lstrip(" \t\r\n")
    if stripped and stripped[0] in FORMULA_PREFIXES:
        return f"'{text}"
    return text


def export_channels_to_csv(
    series_map: dict[str, ChannelSeries],
    selected_channels: Iterable[str],
    flight_name: str,
) -> str:
    """Export selected parsed channels as CSV using native timestamps without silent interpolation.

    Rows are ordered by the sorted union of native timestamps across the selected channels.
    When a channel did not sample at a given timestamp, its cell is left empty.
    """
    valid_channels = list(dict.fromkeys(ch for ch in selected_channels if ch in series_map))
    if not valid_channels:
        raise ValueError("No available channels selected for CSV export.")

    # Map timestamp -> {channel_id: value}
    timeline: dict[float, dict[str, float]] = {}
    for ch_id in valid_channels:
        ch_series = series_map[ch_id]
        for t_val, y_val in zip(ch_series.t_sec, ch_series.values):
            t_key = round(float(t_val), 6)
            bucket = timeline.setdefault(t_key, {})
            bucket[ch_id] = float(y_val)

    buffer = io.StringIO()
    writer = csv.writer(buffer)

    # Header includes unit annotations in column names and a source/integrity flag column
    header = ["flight_name", "t_sec", "interpolated"]
    for ch_id in valid_channels:
        ch = series_map[ch_id]
        header.append(f"{ch_id} ({ch.unit})")
    writer.writerow([sanitize_csv_cell(h) for h in header])

    safe_flight = sanitize_csv_cell(flight_name)
    for t_key in sorted(timeline.keys()):
        row_values = timeline[t_key]
        row: list[str] = [safe_flight, f"{t_key:.6f}", "false"]
        for ch_id in valid_channels:
            val = row_values.get(ch_id)
            row.append("" if val is None else f"{val:.6f}")
        writer.writerow(row)

    return buffer.getvalue()
