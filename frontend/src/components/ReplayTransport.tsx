import { ChevronLeft, ChevronRight, Pause, Play, RotateCcw } from "lucide-react";
import type { AnomalyAlert } from "../types/telemetry";

interface ReplayTransportProps {
  maxTimeSec: number;
  replayTimeSec: number;
  isPlaying: boolean;
  speed: number;
  alerts: AnomalyAlert[];
  onTogglePlay: () => void;
  onReset: () => void;
  onSeek: (timeSec: number) => void;
  onSpeedChange: (speed: number) => void;
}

const SPEEDS = [0.5, 1, 2, 5];

export function ReplayTransport({
  maxTimeSec,
  replayTimeSec,
  isPlaying,
  speed,
  alerts,
  onTogglePlay,
  onReset,
  onSeek,
  onSpeedChange,
}: ReplayTransportProps) {
  const safeMax = Math.max(0.1, maxTimeSec);
  const clamped = Math.min(Math.max(0, replayTimeSec), maxTimeSec);
  const progressPct = maxTimeSec > 0 ? Math.min(100, (clamped / maxTimeSec) * 100) : 0;
  const isAtEnd = maxTimeSec > 0 && clamped >= maxTimeSec - 0.001;
  const stateLabel = isPlaying ? "PLAYING" : isAtEnd ? "END OF LOG" : "PAUSED";

  const rulerTicks = [0, 0.25, 0.5, 0.75, 1].map((frac) => ({
    frac,
    sec: maxTimeSec * frac,
  }));

  return (
    <section className="replay-transport" aria-label="Recorded log replay transport">
      <div className="transport-left">
        <div className="transport-status-row">
          <span className="transport-offline-tag">Recorded log replay · Offline</span>
          <span
            className={`transport-state-pill ${
              isPlaying ? "state-playing" : isAtEnd ? "state-end" : "state-paused"
            }`}
          >
            {stateLabel}
          </span>
        </div>

        <div className="transport-buttons">
          <button
            type="button"
            className="btn btn-transport-primary"
            onClick={onTogglePlay}
            disabled={maxTimeSec <= 0}
            aria-label={isPlaying ? "Pause recorded replay" : "Play recorded replay"}
          >
            {isPlaying ? <Pause size={15} strokeWidth={1.6} /> : <Play size={15} strokeWidth={1.6} />}
            <span>{isPlaying ? "Pause" : "Play"}</span>
          </button>

          <button
            type="button"
            className="btn btn-instrument"
            onClick={onReset}
            disabled={maxTimeSec <= 0}
            aria-label="Reset replay cursor to start"
            title="Reset cursor to 0.00 s"
          >
            <RotateCcw size={14} strokeWidth={1.6} />
          </button>

          <button
            type="button"
            className="btn btn-instrument"
            onClick={() => onSeek(Math.max(0, clamped - 0.5))}
            disabled={maxTimeSec <= 0 || clamped <= 0}
            aria-label="Step backward 0.5 seconds"
            title="Step -0.5 s"
          >
            <ChevronLeft size={15} strokeWidth={1.6} />
          </button>

          <button
            type="button"
            className="btn btn-instrument"
            onClick={() => onSeek(Math.min(maxTimeSec, clamped + 0.5))}
            disabled={maxTimeSec <= 0 || isAtEnd}
            aria-label="Step forward 0.5 seconds"
            title="Step +0.5 s"
          >
            <ChevronRight size={15} strokeWidth={1.6} />
          </button>

          <label className="transport-speed">
            <span className="sr-only">Playback speed</span>
            <select
              className="select-instrument mono-num"
              value={speed}
              onChange={(e) => onSpeedChange(Number(e.target.value))}
              aria-label="Replay speed multiplier"
            >
              {SPEEDS.map((s) => (
                <option key={s} value={s}>
                  {s}x
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      <div className="transport-timeline">
        <div className="transport-scrubber-wrap">
          <div className="transport-progress-fill" style={{ width: `${progressPct}%` }} />

          {maxTimeSec > 0 &&
            alerts.map((alert) => {
              const leftPct = Math.min(100, Math.max(0, (alert.t_sec / maxTimeSec) * 100));
              return (
                <button
                  key={alert.alert_id}
                  type="button"
                  className={`timeline-alert-tick severity-${alert.severity}`}
                  style={{ left: `${leftPct}%` }}
                  onClick={() => onSeek(alert.t_sec)}
                  title={`${alert.rule_name} @ ${alert.t_sec.toFixed(2)} s (${alert.observed_value} ${alert.unit})`}
                  aria-label={`Jump to ${alert.rule_name} alert at ${alert.t_sec.toFixed(2)} seconds`}
                />
              );
            })}

          <input
            type="range"
            className="transport-range"
            min={0}
            max={safeMax}
            step={0.05}
            value={clamped}
            onChange={(e) => onSeek(Number(e.target.value))}
            disabled={maxTimeSec <= 0}
            aria-label="Recorded log replay timeline scrubber"
          />
        </div>

        <div className="transport-ruler" aria-hidden="true">
          {rulerTicks.map((tick) => (
            <span key={tick.frac} className="ruler-tick mono-num">
              {tick.sec.toFixed(1)}s
            </span>
          ))}
        </div>
      </div>

      <div className="transport-clock">
        <span className="clock-label">CURSOR</span>
        <div className="clock-values mono-num">
          <span className="clock-current">{clamped.toFixed(2)} s</span>
          <span className="clock-divider">/</span>
          <span className="clock-total">{maxTimeSec.toFixed(2)} s</span>
        </div>
      </div>
    </section>
  );
}
