import type { ChannelSeries, RuleThresholds } from "../types/telemetry";

export interface SampleReadout {
  tSec: number;
  value: number;
}

/**
 * Find the nearest recorded sample at or before `cursorSec` using binary search.
 * Never fabricates or interpolates across missing intervals.
 */
export function findNearestPriorSample(
  series: ChannelSeries | undefined,
  cursorSec: number
): SampleReadout | null {
  if (!series || series.t_sec.length === 0) {
    return null;
  }
  const ts = series.t_sec;
  const vals = series.values;
  if (cursorSec < ts[0]) {
    return null;
  }
  let lo = 0;
  let hi = ts.length - 1;
  while (lo < hi) {
    const mid = Math.ceil((lo + hi) / 2);
    if (ts[mid] <= cursorSec) {
      lo = mid;
    } else {
      hi = mid - 1;
    }
  }
  return {
    tSec: ts[lo],
    value: vals[lo],
  };
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return "0.0 s";
  }
  if (seconds < 60) {
    return `${seconds.toFixed(1)} s`;
  }
  const mins = Math.floor(seconds / 60);
  const rem = seconds - mins * 60;
  return `${mins}m ${rem.toFixed(1)}s`;
}

export function formatValue(value: number, channelId: string, unit: string): string {
  if (channelId === "gps_fix_type") {
    const code = Math.round(value);
    if (code <= 1) return `${code} (No fix)`;
    if (code === 2) return `${code} (2D)`;
    if (code === 3) return `${code} (3D)`;
    return `${code} (RTK/Adv)`;
  }
  if (unit === "count" || unit === "enum") {
    return String(Math.round(value));
  }
  if (channelId === "gps_lat_deg" || channelId === "gps_lon_deg") {
    return value.toFixed(5);
  }
  return value.toFixed(2);
}

export interface SeriesStats {
  min: number;
  max: number;
  mean: number;
}

export function computeSeriesStats(series: ChannelSeries): SeriesStats | null {
  const vals = series.values;
  if (vals.length === 0) return null;
  let min = vals[0];
  let max = vals[0];
  let sum = 0;
  for (let i = 0; i < vals.length; i += 1) {
    const v = vals[i];
    if (v < min) min = v;
    if (v > max) max = v;
    sum += v;
  }
  return {
    min,
    max,
    mean: sum / vals.length,
  };
}

export interface ChannelGroupSpec {
  id: string;
  label: string;
  channelIds: string[];
}

export const CHANNEL_GROUPS: ChannelGroupSpec[] = [
  {
    id: "position",
    label: "Position & Altitude",
    channelIds: ["altitude_m", "gps_altitude_m"],
  },
  {
    id: "velocity",
    label: "Velocity & Rates",
    channelIds: ["ground_speed_mps", "alt_rate_mps", "speed_rate_mps2"],
  },
  {
    id: "attitude",
    label: "Attitude (Euler)",
    channelIds: ["roll_deg", "pitch_deg", "yaw_deg"],
  },
  {
    id: "power",
    label: "Power / Battery",
    channelIds: ["battery_voltage_v", "battery_current_a"],
  },
  {
    id: "gps",
    label: "GPS Navigation",
    channelIds: ["gps_satellites", "gps_fix_type", "gps_lat_deg", "gps_lon_deg"],
  },
];

export interface TraceVisualStyle {
  color: string;
  dash: "solid" | "dash" | "dot" | "dashdot" | "longdash";
}

export const TRACE_STYLES: TraceVisualStyle[] = [
  { color: "#36C5D8", dash: "solid" },
  { color: "#E5A642", dash: "dash" },
  { color: "#7CB9F7", dash: "dot" },
  { color: "#3FB984", dash: "dashdot" },
  { color: "#D69EFA", dash: "longdash" },
  { color: "#F27D72", dash: "solid" },
];

export interface ThresholdPreset {
  id: string;
  label: string;
  description: string;
  thresholds: RuleThresholds;
}

export const THRESHOLD_PRESETS: ThresholdPreset[] = [
  {
    id: "nominal-4s",
    label: "Illustrative 4S LiPo",
    description: "Default student demo limits (14.4 V battery, 1.0 s GPS gap, 5.0 m/s alt rate)",
    thresholds: {
      low_battery_voltage_v: 14.4,
      gps_gap_max_sec: 1.0,
      max_alt_rate_mps: 5.0,
      max_speed_rate_mps2: 8.0,
    },
  },
  {
    id: "demo-sensitive",
    label: "Sensitive Bench Demo",
    description: "Highlights voltage sag & climb changes inside the short SITL sample (15.9 V, 0.8 m/s)",
    thresholds: {
      low_battery_voltage_v: 15.9,
      gps_gap_max_sec: 0.2,
      max_alt_rate_mps: 0.8,
      max_speed_rate_mps2: 0.04,
    },
  },
  {
    id: "nominal-6s",
    label: "Illustrative 6S LiPo",
    description: "Adjusted voltage floor for 6S packs (21.6 V battery, 1.0 s GPS gap)",
    thresholds: {
      low_battery_voltage_v: 21.6,
      gps_gap_max_sec: 1.0,
      max_alt_rate_mps: 5.0,
      max_speed_rate_mps2: 8.0,
    },
  },
];
