import { AlertTriangle, ArrowUpRight } from "lucide-react";
import type {
  AnomalyAlert,
  ChannelAvailability,
  ChannelSeries,
  RuleEvaluationSummary,
} from "../types/telemetry";
import { findNearestPriorSample, formatValue } from "../utils/telemetry";

interface InstrumentRailProps {
  channels: ChannelAvailability[];
  seriesMap: Record<string, ChannelSeries>;
  ruleSummaries: RuleEvaluationSummary[];
  alerts: AnomalyAlert[];
  replayTimeSec: number;
  onJumpToAlert: (tSec: number, channel: string) => void;
  onOpenInvestigation: () => void;
}

const PRIMARY_INSTRUMENTS = [
  { id: "altitude_m", label: "Altitude (Up)", unit: "m" },
  { id: "ground_speed_mps", label: "Ground Speed", unit: "m/s" },
  { id: "battery_voltage_v", label: "Battery Bus", unit: "V" },
  { id: "alt_rate_mps", label: "Vertical Speed", unit: "m/s" },
];

const SECONDARY_INSTRUMENTS = [
  { id: "roll_deg", label: "Roll", unit: "deg" },
  { id: "pitch_deg", label: "Pitch", unit: "deg" },
  { id: "yaw_deg", label: "Yaw", unit: "deg" },
  { id: "speed_rate_mps2", label: "Accel (dV/dt)", unit: "m/s^2" },
  { id: "battery_current_a", label: "Current", unit: "A" },
  { id: "gps_satellites", label: "GPS Sats", unit: "count" },
  { id: "gps_fix_type", label: "GPS Fix", unit: "enum" },
  { id: "gps_altitude_m", label: "GPS Alt (MSL)", unit: "m" },
];

export function InstrumentRail({
  channels,
  seriesMap,
  ruleSummaries,
  alerts,
  replayTimeSec,
  onJumpToAlert,
  onOpenInvestigation,
}: InstrumentRailProps) {
  const availMap = new Map(channels.map((c) => [c.channel_id, c]));
  const summaryByChannel = new Map(ruleSummaries.map((r) => [r.channel, r]));

  const nearbyAlerts = alerts
    .filter((a) => Math.abs(a.t_sec - replayTimeSec) <= 2.5)
    .slice(0, 3);
  const displayAlerts = nearbyAlerts.length > 0 ? nearbyAlerts : alerts.slice(0, 3);

  const getInstrumentStatus = (channelId: string): "ok" | "alert" | "missing" | "neutral" => {
    const ch = availMap.get(channelId);
    if (!ch || !ch.available) return "missing";
    const rule = summaryByChannel.get(channelId);
    if (!rule) return "neutral";
    if (rule.status === "alert") return "alert";
    if (rule.status === "ok") return "ok";
    return "neutral";
  };

  return (
    <aside className="console-rail rail-right" aria-label="Avionics instrument readouts">
      <div className="rail-header">
        <div>
          <h2 className="rail-title">Instrument Readout</h2>
          <p className="rail-subtitle mono-num">Nearest prior sample @ {replayTimeSec.toFixed(2)} s</p>
        </div>
      </div>

      <div className="instrument-primary-grid">
        {PRIMARY_INSTRUMENTS.map((inst) => {
          const ch = availMap.get(inst.id);
          const series = seriesMap[inst.id];
          const sample = findNearestPriorSample(series, replayTimeSec);
          const status = getInstrumentStatus(inst.id);

          return (
            <div key={inst.id} className={`instrument-box status-border-${status}`}>
              <div className="instrument-box-head">
                <span className="instrument-label">{inst.label}</span>
                <span className={`instrument-state state-${status}`}>
                  {status === "missing"
                    ? "N/A"
                    : status === "alert"
                      ? "ALERT"
                      : status === "ok"
                        ? "NOM"
                        : "OBS"}
                </span>
              </div>

              {!ch?.available ? (
                <div className="instrument-na">Not in log</div>
              ) : sample ? (
                <>
                  <div className="instrument-figure mono-num">
                    {formatValue(sample.value, inst.id, inst.unit)}
                    <span className="instrument-unit">{inst.unit}</span>
                  </div>
                  <div className="instrument-sample-ts mono-num">
                    @ {sample.tSec.toFixed(2)} s
                  </div>
                </>
              ) : (
                <>
                  <div className="instrument-presample">Pre-sample</div>
                  <div className="instrument-sample-ts mono-num">
                    Starts {series?.t_sec[0]?.toFixed(2) ?? "—"} s
                  </div>
                </>
              )}
            </div>
          );
        })}
      </div>

      <div className="instrument-secondary-section">
        <div className="channel-group-title">Secondary Avionics Channels</div>
        <div className="instrument-secondary-list">
          {SECONDARY_INSTRUMENTS.map((inst) => {
            const ch = availMap.get(inst.id);
            const series = seriesMap[inst.id];
            const sample = findNearestPriorSample(series, replayTimeSec);

            return (
              <div key={inst.id} className="instrument-row">
                <span className="instrument-row-label">{inst.label}</span>
                <span className="instrument-row-val mono-num">
                  {!ch?.available ? (
                    <span className="muted-na">NOT IN LOG</span>
                  ) : sample ? (
                    <>
                      {formatValue(sample.value, inst.id, inst.unit)}{" "}
                      <span className="instrument-row-unit">
                        {inst.unit === "count" || inst.unit === "enum" ? "" : inst.unit}
                      </span>
                    </>
                  ) : (
                    <span className="muted-na">WAIT</span>
                  )}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <div className="instrument-alert-context">
        <div className="alert-context-head">
          <span className="channel-group-title">
            {nearbyAlerts.length > 0 ? "Cursor Window Alerts" : "Flagged Review Candidates"}
          </span>
          <button type="button" className="btn-link" onClick={onOpenInvestigation}>
            Review ({alerts.length})
          </button>
        </div>

        {displayAlerts.length === 0 ? (
          <p className="alert-context-empty">
            No rule-based indicators triggered under current thresholds.
          </p>
        ) : (
          <div className="alert-context-list">
            {displayAlerts.map((alert) => (
              <button
                key={alert.alert_id}
                type="button"
                className={`alert-context-item severity-${alert.severity}`}
                onClick={() => onJumpToAlert(alert.t_sec, alert.channel)}
              >
                <div className="alert-context-top">
                  <span className="alert-context-rule">
                    <AlertTriangle size={12} strokeWidth={1.6} />
                    <span>{alert.rule_name}</span>
                  </span>
                  <span className="mono-num alert-context-t">
                    {alert.t_sec.toFixed(2)}s <ArrowUpRight size={11} strokeWidth={1.6} />
                  </span>
                </div>
                <div className="alert-context-detail mono-num">
                  {alert.observed_value.toFixed(2)} {alert.unit} (limit {alert.threshold_value}{" "}
                  {alert.unit})
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </aside>
  );
}
