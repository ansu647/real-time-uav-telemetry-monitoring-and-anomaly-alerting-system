import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Database,
  FileUp,
  Info,
  Layers,
  MapPin,
  Trash2,
} from "lucide-react";
import {
  deleteFlight,
  evaluateFlightRules,
  getFlight,
  getHealth,
  listFlights,
  listSamples,
  loadSample,
  uploadUlogFile,
} from "./api/client";
import { AlertsPanel } from "./components/AlertsPanel";
import { ChannelBrowser } from "./components/ChannelBrowser";
import { GpsTrackChart } from "./components/GpsTrackChart";
import { InstrumentRail } from "./components/InstrumentRail";
import { PlotlyChart } from "./components/PlotlyChart";
import { ReplayTransport } from "./components/ReplayTransport";
import { TopicInspector } from "./components/TopicInspector";
import type {
  FlightDetailResponse,
  FlightMetadata,
  HealthResponse,
  RuleThresholds,
  SampleDatasetDescriptor,
} from "./types/telemetry";
import { formatDuration, TRACE_STYLES } from "./utils/telemetry";

type WorkspaceView = "plots" | "track" | "alerts" | "inspector";

const DEFAULT_CHANNEL_PRIORITY = [
  "altitude_m",
  "battery_voltage_v",
  "ground_speed_mps",
  "roll_deg",
];

const DEFAULT_THRESHOLDS: RuleThresholds = {
  low_battery_voltage_v: 14.4,
  gps_gap_max_sec: 1.0,
  max_alt_rate_mps: 5.0,
  max_speed_rate_mps2: 8.0,
};

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [samples, setSamples] = useState<SampleDatasetDescriptor[]>([]);
  const [flights, setFlights] = useState<FlightMetadata[]>([]);
  const [activeFlight, setActiveFlight] = useState<FlightDetailResponse | null>(null);
  const [activeView, setActiveView] = useState<WorkspaceView>("plots");
  const [selectedChannels, setSelectedChannels] = useState<string[]>([]);
  const [focusedChannelId, setFocusedChannelId] = useState<string | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [isSlowWake, setIsSlowWake] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isEvaluating, setIsEvaluating] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Recorded log replay state (client-side cursor, no WebSocket)
  const [replayTimeSec, setReplayTimeSec] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [replaySpeed, setReplaySpeed] = useState(1);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const applySelectedDefaults = useCallback((detail: FlightDetailResponse) => {
    const avail = new Set(detail.metadata.available_channels);
    const preferred = DEFAULT_CHANNEL_PRIORITY.filter((ch) => avail.has(ch));
    if (preferred.length > 0) {
      setSelectedChannels(preferred);
    } else {
      setSelectedChannels(detail.metadata.available_channels.slice(0, 3));
    }
    setFocusedChannelId(null);
    const maxSpan = Object.values(detail.series).reduce((acc, s) => {
      const last = s.t_sec.length > 0 ? s.t_sec[s.t_sec.length - 1] : 0;
      return Math.max(acc, last);
    }, 0);
    setReplayTimeSec(maxSpan > 0 ? Math.min(1.0, Number((maxSpan * 0.1).toFixed(2))) : 0);
    setIsPlaying(false);
  }, []);

  const refreshAll = useCallback(async () => {
    setIsLoading(true);
    setErrorMsg(null);
    const slowTimer = window.setTimeout(() => setIsSlowWake(true), 1200);
    try {
      const [h, sampleList, flightList] = await Promise.all([
        getHealth(),
        listSamples(),
        listFlights(),
      ]);
      setHealth(h);
      setSamples(sampleList);
      setFlights(flightList);

      if (flightList.length > 0) {
        const firstDetail = await getFlight(flightList[0].flight_id);
        setActiveFlight(firstDetail);
        applySelectedDefaults(firstDetail);
      } else if (sampleList.length > 0) {
        const loaded = await loadSample(sampleList[0].sample_id);
        setActiveFlight(loaded);
        setFlights([loaded.metadata]);
        applySelectedDefaults(loaded);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to initialize telemetry backend.");
    } finally {
      window.clearTimeout(slowTimer);
      setIsSlowWake(false);
      setIsLoading(false);
    }
  }, [applySelectedDefaults]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const maxDataSpanSec = useMemo(() => {
    if (!activeFlight) return 0;
    const maxSeriesT = Object.values(activeFlight.series).reduce((acc, s) => {
      const last = s.t_sec.length > 0 ? s.t_sec[s.t_sec.length - 1] : 0;
      return Math.max(acc, last);
    }, 0);
    return maxSeriesT || activeFlight.metadata.data_span_sec;
  }, [activeFlight]);

  useEffect(() => {
    if (!isPlaying || maxDataSpanSec <= 0) return;
    const intervalMs = 100;
    const timer = window.setInterval(() => {
      setReplayTimeSec((prev) => {
        const next = prev + (intervalMs / 1000) * replaySpeed;
        if (next >= maxDataSpanSec) {
          setIsPlaying(false);
          return maxDataSpanSec;
        }
        return next;
      });
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [isPlaying, replaySpeed, maxDataSpanSec]);

  const handleSelectFlight = async (flightId: string) => {
    setErrorMsg(null);
    setIsLoading(true);
    try {
      const detail = await getFlight(flightId);
      setActiveFlight(detail);
      applySelectedDefaults(detail);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load selected flight.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleLoadSample = async (sampleId: string) => {
    setErrorMsg(null);
    setIsLoading(true);
    try {
      const detail = await loadSample(sampleId, activeFlight?.thresholds ?? DEFAULT_THRESHOLDS);
      setActiveFlight(detail);
      const updatedList = await listFlights();
      setFlights(updatedList);
      applySelectedDefaults(detail);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load sample dataset.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleFileSelected = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setErrorMsg(null);
    const maxMb = health?.max_upload_mb ?? 10;
    if (!file.name.toLowerCase().endsWith(".ulg")) {
      setErrorMsg("Unsupported file extension. Please select a PX4 .ulg flight log.");
      return;
    }
    if (file.size > maxMb * 1024 * 1024) {
      setErrorMsg(`Selected file exceeds the ${maxMb} MB upload size limit.`);
      return;
    }

    setIsUploading(true);
    try {
      const detail = await uploadUlogFile(file, activeFlight?.thresholds ?? DEFAULT_THRESHOLDS);
      setActiveFlight(detail);
      const updatedList = await listFlights();
      setFlights(updatedList);
      applySelectedDefaults(detail);
      setActiveView("plots");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to upload and parse .ulg file.");
    } finally {
      setIsUploading(false);
    }
  };

  const handleApplyThresholds = async (next: RuleThresholds) => {
    if (!activeFlight) return;
    setErrorMsg(null);
    setIsEvaluating(true);
    try {
      const updated = await evaluateFlightRules(activeFlight.metadata.flight_id, next);
      setActiveFlight(updated);
      const updatedList = await listFlights();
      setFlights(updatedList);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to re-evaluate anomaly rules.");
    } finally {
      setIsEvaluating(false);
    }
  };

  const handleDeleteFlight = async (flightId: string) => {
    setErrorMsg(null);
    try {
      await deleteFlight(flightId);
      const updatedList = await listFlights();
      setFlights(updatedList);
      if (updatedList.length > 0) {
        const nextDetail = await getFlight(updatedList[0].flight_id);
        setActiveFlight(nextDetail);
        applySelectedDefaults(nextDetail);
      } else {
        setActiveFlight(null);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to delete flight record.");
    }
  };

  const toggleChannel = (channelId: string) => {
    setSelectedChannels((prev) => {
      const next = prev.includes(channelId)
        ? prev.filter((c) => c !== channelId)
        : [...prev, channelId];
      if (focusedChannelId && !next.includes(focusedChannelId)) {
        setFocusedChannelId(null);
      }
      return next;
    });
  };

  const handleJumpToTime = (tSec: number, channel: string) => {
    if (activeFlight?.series[channel] && !selectedChannels.includes(channel)) {
      setSelectedChannels((prev) => [channel, ...prev]);
    }
    setIsPlaying(false);
    setReplayTimeSec(Math.min(Math.max(0, tSec), maxDataSpanSec));
    setActiveView("plots");
  };

  const thresholdForChannel = (channelId: string): number | undefined => {
    if (!activeFlight) return undefined;
    if (channelId === "battery_voltage_v") return activeFlight.thresholds.low_battery_voltage_v;
    if (channelId === "alt_rate_mps") return activeFlight.thresholds.max_alt_rate_mps;
    if (channelId === "speed_rate_mps2") return activeFlight.thresholds.max_speed_rate_mps2;
    return undefined;
  };

  const hasGpsCoords = Boolean(
    activeFlight?.series.gps_lat_deg &&
      activeFlight?.series.gps_lon_deg &&
      activeFlight.series.gps_lat_deg.t_sec.length >= 2
  );

  const uploadDisabled = health === null || !health.allow_remote_uploads;
  const maxUploadMb = health?.max_upload_mb ?? 10;

  const visiblePlotChannels = focusedChannelId
    ? selectedChannels.filter((id) => id === focusedChannelId)
    : selectedChannels;

  return (
    <div className="console-shell">
      <header className="mission-header">
        <div className="mission-identity">
          <div className="mission-title-line">
            <span className="mission-emblem" aria-hidden="true" />
            <h1>Real-Time UAV Telemetry Monitoring and Anomaly Alerting System</h1>
            <span className="mode-badge mode-postflight">Post-Flight · Read-Only</span>
            {health?.public_demo_mode && (
              <span className="mode-badge mode-demo">Public Demo</span>
            )}
          </div>
          <p className="mission-subtitle">
            Post-flight PX4 ULog Analysis · Recorded-Log Replay · Anomaly Review (not a live
            aircraft telemetry link or certified flight-safety system)
          </p>
        </div>

        <div className="mission-import-controls">
          <label className="flight-select-wrap">
            <span className="sr-only">Active flight log</span>
            <select
              className="select-instrument"
              value={activeFlight?.metadata.flight_id ?? ""}
              onChange={(e) => void handleSelectFlight(e.target.value)}
              disabled={isLoading || flights.length === 0}
              aria-label="Select analyzed flight log"
            >
              {flights.map((f) => (
                <option key={f.flight_id} value={f.flight_id}>
                  {f.file_name} ({f.source_type === "sample" ? "Sample" : "Uploaded"})
                </option>
              ))}
            </select>
          </label>

          <input
            ref={fileInputRef}
            type="file"
            accept=".ulg"
            className="sr-only"
            onChange={(e) => void handleFileSelected(e)}
            disabled={uploadDisabled || isUploading}
          />
          <button
            type="button"
            className="btn btn-import"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploadDisabled || isUploading}
            title={
              uploadDisabled
                ? "Remote .ulg uploads are disabled in public demo mode; use bundled samples or run locally."
                : `Import a recorded PX4 .ulg file (max ${maxUploadMb} MB)`
            }
          >
            <FileUp size={15} strokeWidth={1.6} />
            <span>{isUploading ? "Parsing .ulg..." : `Import .ulg (≤${maxUploadMb} MB)`}</span>
          </button>

          {activeFlight && activeFlight.metadata.source_type === "uploaded" && (
            <button
              type="button"
              className="btn btn-instrument"
              onClick={() => void handleDeleteFlight(activeFlight.metadata.flight_id)}
              title="Remove uploaded flight record"
              aria-label="Remove uploaded flight record"
            >
              <Trash2 size={14} strokeWidth={1.6} />
            </button>
          )}
        </div>
      </header>

      {/* Compact Mission Context Strip */}
      <section className="mission-strip" aria-label="Mission log context and bundled samples">
        {samples.length > 0 && (
          <div className="mission-samples">
            <span className="strip-key">SAMPLES</span>
            <div className="sample-btn-group">
              {samples.map((s) => {
                const isActive = activeFlight?.metadata.flight_id === s.sample_id;
                return (
                  <button
                    key={s.sample_id}
                    type="button"
                    className={`sample-btn ${isActive ? "sample-btn-active" : ""}`}
                    onClick={() => void handleLoadSample(s.sample_id)}
                    title={`${s.description} (${s.license_name})`}
                    disabled={isLoading}
                  >
                    <span>{s.file_name}</span>
                    <span className="sample-btn-tag mono-num">
                      {s.is_simulated ? "SITL" : "HW"} · {(s.size_bytes / (1024 * 1024)).toFixed(1)}M
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {activeFlight && (
          <div className="mission-telemetry-meta">
            <div className="meta-cell">
              <span className="strip-key">SOURCE</span>
              <span className="strip-val">
                {activeFlight.metadata.is_simulated === true
                  ? "PX4 SITL Simulation"
                  : activeFlight.metadata.is_simulated === false
                    ? "Hardware Log"
                    : "Recorded Log"}
              </span>
            </div>
            <div className="meta-cell">
              <span className="strip-key">VEHICLE / OS</span>
              <span className="strip-val mono-num">
                {activeFlight.metadata.hardware_name ?? "Unspecified"}
                {activeFlight.metadata.os_name ? ` · ${activeFlight.metadata.os_name}` : ""}
              </span>
            </div>
            <div className="meta-cell">
              <span className="strip-key">DATA SPAN</span>
              <span className="strip-val mono-num">
                {formatDuration(maxDataSpanSec)}
                {Math.abs(activeFlight.metadata.duration_sec - maxDataSpanSec) > 1
                  ? ` (hdr ${formatDuration(activeFlight.metadata.duration_sec)})`
                  : ""}
              </span>
            </div>
            <div className="meta-cell">
              <span className="strip-key">TOPICS / CH</span>
              <span className="strip-val mono-num">
                {activeFlight.metadata.topic_count} topics ·{" "}
                {activeFlight.metadata.available_channels.length}/{activeFlight.channels.length} ch
              </span>
            </div>
            <div className="meta-cell">
              <span className="strip-key">PARSER</span>
              <span className="strip-val mono-num">
                {activeFlight.metadata.non_monotonic_total === 0
                  ? "Monotonic OK"
                  : `${activeFlight.metadata.non_monotonic_total} non-mono dropped`}
              </span>
            </div>
            <div className="meta-cell">
              <span className="strip-key">INDICATORS</span>
              <span
                className={`strip-val mono-num ${
                  activeFlight.alerts.length > 0 ? "val-caution" : "val-nominal"
                }`}
              >
                {activeFlight.alerts.length} flagged
              </span>
            </div>
          </div>
        )}
      </section>

      {health?.public_demo_mode && (
        <div className="console-banner banner-info" role="status">
          <Info size={15} strokeWidth={1.6} />
          <span>
            Public Demo Mode (ephemeral free-tier service may sleep after inactivity). Bundled
            samples load automatically; temporary uploads are deleted immediately after parsing.
          </span>
        </div>
      )}

      {uploadDisabled && (
        <div className="console-banner banner-info" role="status">
          <Info size={15} strokeWidth={1.6} />
          <span>
            Remote .ulg uploads are disabled in this hosted mode. Use the bundled recorded samples
            above or run locally for custom log uploads.
          </span>
        </div>
      )}

      {isSlowWake && (
        <div className="console-banner banner-info" role="status">
          <Info size={15} strokeWidth={1.6} />
          <span>Waking backend service (free-tier cold start can take up to ~60 seconds)...</span>
        </div>
      )}

      {errorMsg && (
        <div className="console-banner banner-error" role="alert">
          <AlertTriangle size={15} strokeWidth={1.6} />
          <span>{errorMsg}</span>
        </div>
      )}

      {activeFlight && (
        <ReplayTransport
          maxTimeSec={maxDataSpanSec}
          replayTimeSec={replayTimeSec}
          isPlaying={isPlaying}
          speed={replaySpeed}
          alerts={activeFlight.alerts}
          onTogglePlay={() => {
            if (!isPlaying && replayTimeSec >= maxDataSpanSec) {
              setReplayTimeSec(0);
            }
            setIsPlaying((p) => !p);
          }}
          onReset={() => {
            setIsPlaying(false);
            setReplayTimeSec(0);
          }}
          onSeek={(t) => {
            setIsPlaying(false);
            setReplayTimeSec(t);
          }}
          onSpeedChange={setReplaySpeed}
        />
      )}

      {isLoading && !activeFlight ? (
        <div className="loading-panel">Loading PX4 avionics telemetry console...</div>
      ) : activeFlight ? (
        <div className="console-workspace-grid">
          <ChannelBrowser
            flightId={activeFlight.metadata.flight_id}
            channels={activeFlight.channels}
            selectedChannels={selectedChannels}
            onToggleChannel={toggleChannel}
            onSelectDefaults={() => applySelectedDefaults(activeFlight)}
            onClearAll={() => {
              setSelectedChannels([]);
              setFocusedChannelId(null);
            }}
          />

          <main className="console-center" aria-label="Telemetry analysis workspace">
            <div className="workspace-bar">
              <nav className="workspace-tabs" aria-label="Console views">
                <button
                  type="button"
                  className={`ws-tab ${activeView === "plots" ? "ws-tab-active" : ""}`}
                  onClick={() => setActiveView("plots")}
                >
                  <Activity size={14} strokeWidth={1.6} />
                  <span>Telemetry Plots ({selectedChannels.length})</span>
                </button>
                <button
                  type="button"
                  className={`ws-tab ${activeView === "track" ? "ws-tab-active" : ""}`}
                  onClick={() => setActiveView("track")}
                  disabled={!hasGpsCoords}
                  title={
                    hasGpsCoords
                      ? "Inspect recorded 2D GPS coordinates"
                      : "GPS latitude/longitude not available in this log"
                  }
                >
                  <MapPin size={14} strokeWidth={1.6} />
                  <span>GPS Ground Track</span>
                </button>
                <button
                  type="button"
                  className={`ws-tab ${activeView === "alerts" ? "ws-tab-active" : ""}`}
                  onClick={() => setActiveView("alerts")}
                >
                  <AlertTriangle size={14} strokeWidth={1.6} />
                  <span>Anomaly Investigation ({activeFlight.alerts.length})</span>
                </button>
                <button
                  type="button"
                  className={`ws-tab ${activeView === "inspector" ? "ws-tab-active" : ""}`}
                  onClick={() => setActiveView("inspector")}
                >
                  <Layers size={14} strokeWidth={1.6} />
                  <span>Topics &amp; Units ({activeFlight.topics.length})</span>
                </button>
              </nav>

              {activeView === "plots" && focusedChannelId && (
                <button
                  type="button"
                  className="btn btn-instrument btn-xs"
                  onClick={() => setFocusedChannelId(null)}
                >
                  Show all selected plots
                </button>
              )}
            </div>

            {activeView === "plots" && (
              <>
                {visiblePlotChannels.length === 0 ? (
                  <div className="empty-state">
                    Select one or more available channels from the Channel Browser on the left to
                    inspect recorded time-series plots.
                  </div>
                ) : (
                  <section
                    className={`plots-stack ${focusedChannelId ? "plots-stack-focused" : ""}`}
                    aria-label="Time-series telemetry plots"
                  >
                    {visiblePlotChannels.map((chId, index) => {
                      const chSeries = activeFlight.series[chId];
                      if (!chSeries) return null;
                      const styleIndex = selectedChannels.indexOf(chId);
                      const traceStyle =
                        TRACE_STYLES[(styleIndex >= 0 ? styleIndex : index) % TRACE_STYLES.length];
                      const channelAlerts = activeFlight.alerts.filter((a) => a.channel === chId);
                      return (
                        <PlotlyChart
                          key={chId}
                          series={chSeries}
                          alerts={channelAlerts}
                          replayTimeSec={replayTimeSec}
                          isPrimary={index === 0 && !focusedChannelId}
                          isFocused={focusedChannelId === chId}
                          onToggleFocus={() =>
                            setFocusedChannelId((cur) => (cur === chId ? null : chId))
                          }
                          thresholdValue={thresholdForChannel(chId)}
                          traceColor={traceStyle.color}
                          traceDash={traceStyle.dash}
                        />
                      );
                    })}
                  </section>
                )}
              </>
            )}

            {activeView === "track" && (
              <GpsTrackChart
                latSeries={activeFlight.series.gps_lat_deg}
                lonSeries={activeFlight.series.gps_lon_deg}
                replayTimeSec={replayTimeSec}
              />
            )}

            {activeView === "alerts" && (
              <AlertsPanel
                thresholds={activeFlight.thresholds}
                summaries={activeFlight.rule_summaries}
                alerts={activeFlight.alerts}
                isEvaluating={isEvaluating}
                onApplyThresholds={(next) => void handleApplyThresholds(next)}
                onJumpToTime={handleJumpToTime}
              />
            )}

            {activeView === "inspector" && (
              <TopicInspector
                topics={activeFlight.topics}
                channels={activeFlight.channels}
                telemetryNotes={activeFlight.telemetry_notes}
              />
            )}
          </main>

          <InstrumentRail
            channels={activeFlight.channels}
            seriesMap={activeFlight.series}
            ruleSummaries={activeFlight.rule_summaries}
            alerts={activeFlight.alerts}
            replayTimeSec={replayTimeSec}
            onJumpToAlert={handleJumpToTime}
            onOpenInvestigation={() => setActiveView("alerts")}
          />
        </div>
      ) : (
        <div className="empty-state">
          No flight log loaded. Select a bundled sample dataset or import a PX4 .ulg file.
        </div>
      )}

      <footer className="console-footer">
        <span className="footer-left">
          <Database size={13} strokeWidth={1.6} />
          <span>
            Read-only post-flight PX4 ULog console · Bundled samples from PX4/pyulog (BSD-3-Clause)
          </span>
        </span>
        <span className="footer-right">
          Illustrative rule-based review indicators only — not for live flight control or
          airworthiness certification
        </span>
      </footer>
    </div>
  );
}

export default App;
