import { useEffect, useMemo, useRef } from "react";
import { Maximize2, Minimize2 } from "lucide-react";
import Plotly from "plotly.js-dist-min";
import type { AnomalyAlert, ChannelSeries } from "../types/telemetry";
import { computeSeriesStats, findNearestPriorSample } from "../utils/telemetry";

interface PlotlyChartProps {
  series: ChannelSeries;
  alerts: AnomalyAlert[];
  replayTimeSec: number | null;
  isPrimary?: boolean;
  isFocused?: boolean;
  onToggleFocus?: () => void;
  thresholdValue?: number;
  traceColor?: string;
  traceDash?: "solid" | "dash" | "dot" | "dashdot" | "longdash";
}

export function PlotlyChart({
  series,
  alerts,
  replayTimeSec,
  isPrimary = false,
  isFocused = false,
  onToggleFocus,
  thresholdValue,
  traceColor = "#36C5D8",
  traceDash = "solid",
}: PlotlyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const initializedRef = useRef(false);
  const stats = useMemo(() => computeSeriesStats(series), [series]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const traces: Plotly.Data[] = [
      {
        x: series.t_sec,
        y: series.values,
        type: "scatter",
        mode: "lines",
        name: `${series.label} (${series.unit})`,
        line: {
          color: traceColor,
          dash: traceDash,
          width: isPrimary || isFocused ? 2.1 : 1.7,
        },
        hovertemplate: `%{x:.2f} s<br><b>%{y:.3f}</b> ${series.unit}<extra></extra>`,
      },
    ];

    const valueAlerts = alerts.filter((a) => a.unit === series.unit);
    const intervalAlerts = alerts.filter((a) => a.unit !== series.unit);

    if (valueAlerts.length > 0) {
      traces.push({
        x: valueAlerts.map((a) => a.t_sec),
        y: valueAlerts.map((a) => a.observed_value),
        type: "scatter",
        mode: "markers",
        name: "Rule indicator",
        marker: {
          color: valueAlerts.map((a) => (a.severity === "critical" ? "#E05B5B" : "#E5A642")),
          size: 8,
          symbol: "diamond",
          line: { color: "#0B1219", width: 1 },
        },
        text: valueAlerts.map((a) => `${a.rule_name}: ${a.observed_value} ${a.unit}`),
        hovertemplate: "%{text}<br>t = %{x:.2f} s<extra></extra>",
      });
    }

    if (intervalAlerts.length > 0) {
      const mappedPoints = intervalAlerts
        .map((a) => {
          const sample = findNearestPriorSample(series, a.t_sec);
          return sample
            ? {
                t: a.t_sec,
                y: sample.value,
                severity: a.severity,
                label: `${a.rule_name}: ${a.observed_value} ${a.unit} gap`,
              }
            : null;
        })
        .filter((p): p is NonNullable<typeof p> => p !== null);

      if (mappedPoints.length > 0) {
        traces.push({
          x: mappedPoints.map((p) => p.t),
          y: mappedPoints.map((p) => p.y),
          type: "scatter",
          mode: "markers",
          name: "Timing gap indicator",
          marker: {
            color: mappedPoints.map((p) => (p.severity === "critical" ? "#E05B5B" : "#E5A642")),
            size: 9,
            symbol: "triangle-up",
            line: { color: "#0B1219", width: 1 },
          },
          text: mappedPoints.map((p) => p.label),
          hovertemplate: "%{text}<br>t = %{x:.2f} s<extra></extra>",
        });
      }
    }

    const shapes: Partial<Plotly.Shape>[] = [];
    for (const gapAlert of intervalAlerts) {
      shapes.push({
        type: "line",
        xref: "x",
        x0: gapAlert.t_sec,
        x1: gapAlert.t_sec,
        yref: "paper",
        y0: 0,
        y1: 1,
        line: {
          color: gapAlert.severity === "critical" ? "rgba(224, 91, 91, 0.72)" : "rgba(229, 166, 66, 0.72)",
          width: 1.4,
          dash: "dash",
        },
      });
    }

    if (typeof thresholdValue === "number") {
      shapes.push({
        type: "line",
        xref: "paper",
        x0: 0,
        x1: 1,
        yref: "y",
        y0: thresholdValue,
        y1: thresholdValue,
        line: {
          color: "rgba(229, 166, 66, 0.65)",
          width: 1.2,
          dash: "dot",
        },
      });
    }

    if (replayTimeSec !== null) {
      shapes.push({
        type: "line",
        xref: "x",
        x0: replayTimeSec,
        x1: replayTimeSec,
        yref: "paper",
        y0: 0,
        y1: 1,
        line: {
          color: "#E6EDF3",
          width: 1.4,
          dash: "solid",
        },
      });
    }

    const layout: Partial<Plotly.Layout> = {
      uirevision: series.channel_id,
      margin: { l: 54, r: 14, t: 14, b: 36 },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "#091017",
      font: {
        family: "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
        size: 11,
        color: "#91A2B2",
      },
      xaxis: {
        title: { text: "Elapsed time (s)", font: { size: 10, color: "#91A2B2" } },
        gridcolor: "rgba(145, 162, 178, 0.12)",
        zerolinecolor: "rgba(145, 162, 178, 0.2)",
        tickfont: { color: "#91A2B2", size: 10 },
        showline: true,
        linecolor: "rgba(145, 162, 178, 0.22)",
      },
      yaxis: {
        title: { text: series.unit, font: { size: 10, color: "#91A2B2" } },
        gridcolor: "rgba(145, 162, 178, 0.12)",
        zerolinecolor: "rgba(145, 162, 178, 0.2)",
        tickfont: { color: "#91A2B2", size: 10 },
        showline: true,
        linecolor: "rgba(145, 162, 178, 0.22)",
      },
      showlegend: alerts.length > 0 || typeof thresholdValue === "number",
      legend: {
        orientation: "h",
        x: 0,
        y: 1.11,
        font: { size: 10, color: "#E6EDF3" },
      },
      shapes,
      hovermode: "closest",
    };

    const config: Partial<Plotly.Config> = {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d"],
    };

    void Plotly.react(el, traces, layout, config);
    initializedRef.current = true;
  }, [series, alerts, replayTimeSec, isPrimary, isFocused, thresholdValue, traceColor, traceDash]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const observer = new ResizeObserver(() => {
      if (initializedRef.current) {
        void Plotly.Plots.resize(el);
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      Plotly.purge(el);
    };
  }, []);

  return (
    <div
      className={`plot-frame ${isPrimary ? "plot-frame-primary" : ""} ${
        isFocused ? "plot-frame-focused" : ""
      }`}
    >
      <div className="plot-frame-header">
        <div className="plot-title-block">
          <div className="plot-title-row">
            <span
              className="plot-trace-marker"
              style={{ backgroundColor: traceColor }}
              aria-hidden="true"
            />
            <h3 className="plot-title">{series.label}</h3>
            <span className="plot-unit-badge mono-num">{series.unit}</span>
            {alerts.length > 0 && (
              <span className="plot-alert-count mono-num">
                {alerts.length} indicator{alerts.length > 1 ? "s" : ""}
              </span>
            )}
          </div>
          <p className="plot-meta mono-num">
            {series.source_topic} ({series.source_unit} → {series.unit}) ·{" "}
            {series.t_sec.length.toLocaleString()} pts
            {series.downsampled ? ` / ${series.original_count.toLocaleString()}` : ""} ·{" "}
            {series.interpolated ? "Interpolated" : "Native timestamps"}
            {stats
              ? ` · min ${stats.min.toFixed(2)}, max ${stats.max.toFixed(2)}, avg ${stats.mean.toFixed(2)}`
              : ""}
          </p>
        </div>

        {onToggleFocus && (
          <button
            type="button"
            className="btn btn-instrument btn-xs"
            onClick={onToggleFocus}
            aria-label={isFocused ? `Restore ${series.label} grid view` : `Expand ${series.label}`}
            title={isFocused ? "Exit focus view" : "Focus / expand plot"}
          >
            {isFocused ? <Minimize2 size={13} strokeWidth={1.6} /> : <Maximize2 size={13} strokeWidth={1.6} />}
            <span>{isFocused ? "Restore" : "Focus"}</span>
          </button>
        )}
      </div>
      <div
        ref={containerRef}
        className={`plotly-canvas ${isPrimary ? "plotly-primary" : ""} ${
          isFocused ? "plotly-focused" : ""
        }`}
      />
    </div>
  );
}
