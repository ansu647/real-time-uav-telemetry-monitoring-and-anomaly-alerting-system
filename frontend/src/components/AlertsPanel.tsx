import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Info, MinusCircle, SlidersHorizontal } from "lucide-react";
import type { AnomalyAlert, RuleEvaluationSummary, RuleThresholds } from "../types/telemetry";
import { THRESHOLD_PRESETS } from "../utils/telemetry";

interface AlertsPanelProps {
  thresholds: RuleThresholds;
  summaries: RuleEvaluationSummary[];
  alerts: AnomalyAlert[];
  isEvaluating: boolean;
  onApplyThresholds: (next: RuleThresholds) => void;
  onJumpToTime: (tSec: number, channel: string) => void;
}

interface ThresholdDraftStrings {
  low_battery_voltage_v: string;
  gps_gap_max_sec: string;
  max_alt_rate_mps: string;
  max_speed_rate_mps2: string;
}

function toDraftStrings(t: RuleThresholds): ThresholdDraftStrings {
  return {
    low_battery_voltage_v: String(t.low_battery_voltage_v),
    gps_gap_max_sec: String(t.gps_gap_max_sec),
    max_alt_rate_mps: String(t.max_alt_rate_mps),
    max_speed_rate_mps2: String(t.max_speed_rate_mps2),
  };
}

export function AlertsPanel({
  thresholds,
  summaries,
  alerts,
  isEvaluating,
  onApplyThresholds,
  onJumpToTime,
}: AlertsPanelProps) {
  const [draft, setDraft] = useState<ThresholdDraftStrings>(() => toDraftStrings(thresholds));
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    setDraft(toDraftStrings(thresholds));
    setValidationError(null);
  }, [thresholds]);

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const bat = Number(draft.low_battery_voltage_v);
    const gps = Number(draft.gps_gap_max_sec);
    const alt = Number(draft.max_alt_rate_mps);
    const spd = Number(draft.max_speed_rate_mps2);

    if (
      !Number.isFinite(bat) ||
      bat < 0 ||
      bat > 100 ||
      !Number.isFinite(gps) ||
      gps <= 0 ||
      gps > 60 ||
      !Number.isFinite(alt) ||
      alt <= 0 ||
      alt > 100 ||
      !Number.isFinite(spd) ||
      spd <= 0 ||
      spd > 100
    ) {
      setValidationError(
        "Enter valid finite threshold numbers: battery 0–100 V, GPS gap >0–60 s, rates >0–100."
      );
      return;
    }

    setValidationError(null);
    onApplyThresholds({
      low_battery_voltage_v: bat,
      gps_gap_max_sec: gps,
      max_alt_rate_mps: alt,
      max_speed_rate_mps2: spd,
    });
  };

  return (
    <div className="alerts-layout">
      <div className="safety-notice" role="note">
        <Info size={16} strokeWidth={1.5} />
        <span>
          Thresholds below are illustrative student-prototype parameters for post-flight review
          candidates. They are not certified airworthiness limits or flight-safety guarantees.
        </span>
      </div>

      <section className="panel-card">
        <div className="panel-header">
          <div className="panel-title-row">
            <SlidersHorizontal size={16} strokeWidth={1.5} />
            <h2>Rule thresholds configuration</h2>
          </div>
          <div className="preset-row">
            {THRESHOLD_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className="btn btn-ghost btn-sm"
                title={preset.description}
                onClick={() => {
                  setDraft(toDraftStrings(preset.thresholds));
                  setValidationError(null);
                  onApplyThresholds(preset.thresholds);
                }}
                disabled={isEvaluating}
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        {validationError && (
          <div className="error-banner" role="alert" style={{ marginBottom: 12 }}>
            <AlertTriangle size={16} strokeWidth={1.5} />
            <span>{validationError}</span>
          </div>
        )}

        <form className="threshold-form" onSubmit={handleSubmit}>
          <label className="field-group">
            <span className="field-label">Low battery floor (V)</span>
            <input
              type="number"
              step="0.1"
              min="0"
              max="100"
              className="number-input mono-num"
              value={draft.low_battery_voltage_v}
              onChange={(e) =>
                setDraft((d) => ({ ...d, low_battery_voltage_v: e.target.value }))
              }
            />
          </label>

          <label className="field-group">
            <span className="field-label">Max GPS update gap (s)</span>
            <input
              type="number"
              step="0.05"
              min="0.05"
              max="60"
              className="number-input mono-num"
              value={draft.gps_gap_max_sec}
              onChange={(e) => setDraft((d) => ({ ...d, gps_gap_max_sec: e.target.value }))}
            />
          </label>

          <label className="field-group">
            <span className="field-label">Max vertical rate |dAlt/dt| (m/s)</span>
            <input
              type="number"
              step="0.1"
              min="0.1"
              max="100"
              className="number-input mono-num"
              value={draft.max_alt_rate_mps}
              onChange={(e) => setDraft((d) => ({ ...d, max_alt_rate_mps: e.target.value }))}
            />
          </label>

          <label className="field-group">
            <span className="field-label">Max speed rate |dSpeed/dt| (m/s^2)</span>
            <input
              type="number"
              step="0.01"
              min="0.01"
              max="100"
              className="number-input mono-num"
              value={draft.max_speed_rate_mps2}
              onChange={(e) =>
                setDraft((d) => ({ ...d, max_speed_rate_mps2: e.target.value }))
              }
            />
          </label>

          <div className="threshold-actions">
            <button type="submit" className="btn btn-primary" disabled={isEvaluating}>
              {isEvaluating ? "Evaluating..." : "Apply & re-evaluate"}
            </button>
          </div>
        </form>
      </section>

      <section className="rule-summary-grid" aria-label="Rule status summary">
        {summaries.map((rule) => (
          <div key={rule.rule_id} className={`rule-card rule-status-${rule.status}`}>
            <div className="rule-card-head">
              <span className="rule-card-title">{rule.rule_name}</span>
              <span className={`status-pill status-${rule.status}`}>
                {rule.status === "ok" && <CheckCircle2 size={14} strokeWidth={1.5} />}
                {rule.status === "alert" && <AlertTriangle size={14} strokeWidth={1.5} />}
                {rule.status === "not_available" && <MinusCircle size={14} strokeWidth={1.5} />}
                <span>
                  {rule.status === "not_available"
                    ? "Not available"
                    : rule.status === "alert"
                      ? `${rule.alert_count} alert(s)`
                      : "Within limit"}
                </span>
              </span>
            </div>
            <p className="rule-card-desc">{rule.explanation}</p>
            <div className="rule-card-meta mono-num">
              Channel: {rule.channel} · Limit: {rule.configured_threshold} {rule.unit}
            </div>
          </div>
        ))}
      </section>

      <section className="panel-card">
        <div className="panel-header">
          <h2>Explainable anomaly indicators ({alerts.length})</h2>
        </div>

        {alerts.length === 0 ? (
          <div className="empty-state">
            No rule-based indicators triggered under the active thresholds. Try choosing the
            &ldquo;Sensitive Bench Demo&rdquo; preset above to inspect threshold detection on
            minor changes in the sample log.
          </div>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Time (s)</th>
                  <th>Severity</th>
                  <th>Rule</th>
                  <th>Channel</th>
                  <th className="num-col">Observed</th>
                  <th className="num-col">Threshold</th>
                  <th>Explanation</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {alerts.map((alert) => (
                  <tr key={alert.alert_id}>
                    <td className="mono-num">{alert.t_sec.toFixed(3)}</td>
                    <td>
                      <span className={`severity-badge severity-${alert.severity}`}>
                        {alert.severity}
                      </span>
                    </td>
                    <td>{alert.rule_name}</td>
                    <td>
                      <code>{alert.channel}</code>
                    </td>
                    <td className="num-col mono-num">
                      {alert.observed_value.toFixed(3)} {alert.unit}
                    </td>
                    <td className="num-col mono-num">
                      {alert.threshold_value.toFixed(3)} {alert.unit}
                    </td>
                    <td className="explanation-cell">{alert.explanation}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => onJumpToTime(alert.t_sec, alert.channel)}
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
