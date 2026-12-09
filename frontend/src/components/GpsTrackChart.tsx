import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";
import type { ChannelSeries } from "../types/telemetry";
import { findNearestPriorSample } from "../utils/telemetry";

interface GpsTrackChartProps {
  latSeries: ChannelSeries | undefined;
  lonSeries: ChannelSeries | undefined;
  replayTimeSec: number;
}

export function GpsTrackChart({ latSeries, lonSeries, replayTimeSec }: GpsTrackChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const initializedRef = useRef(false);

  const hasValidCoords =
    Boolean(latSeries && lonSeries) &&
    latSeries!.t_sec.length >= 2 &&
    lonSeries!.t_sec.length >= 2 &&
    latSeries!.values.some((v) => Math.abs(v) > 0.001) &&
    lonSeries!.values.some((v) => Math.abs(v) > 0.001);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !hasValidCoords || !latSeries || !lonSeries) return;

    const count = Math.min(latSeries.values.length, lonSeries.values.length);
    const lons = lonSeries.values.slice(0, count);
    const lats = latSeries.values.slice(0, count);
    const times = latSeries.t_sec.slice(0, count);

    const curLat = findNearestPriorSample(latSeries, replayTimeSec);
    const curLon = findNearestPriorSample(lonSeries, replayTimeSec);

    const traces: Plotly.Data[] = [
      {
        x: lons,
        y: lats,
        type: "scatter",
        mode: "lines+markers",
        name: "Recorded GPS track",
        line: { color: "#36C5D8", width: 2 },
        marker: { color: "#36C5D8", size: 4 },
        text: times.map((t) => `t = ${t.toFixed(2)} s`),
        hovertemplate: "Lon: %{x:.6f}°<br>Lat: %{y:.6f}°<br>%{text}<extra></extra>",
      },
      {
        x: [lons[0]],
        y: [lats[0]],
        type: "scatter",
        mode: "markers",
        name: "Start",
        marker: { color: "#3FB984", size: 9, symbol: "circle" },
      },
    ];

    if (curLat && curLon) {
      traces.push({
        x: [curLon.value],
        y: [curLat.value],
        type: "scatter",
        mode: "markers",
        name: "Replay cursor",
        marker: {
          color: "#E5A642",
          size: 11,
          symbol: "cross",
          line: { color: "#E6EDF3", width: 1.5 },
        },
      });
    }

    const layout: Partial<Plotly.Layout> = {
      uirevision: "gps-track",
      margin: { l: 68, r: 20, t: 20, b: 44 },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "#091017",
      font: {
        family: "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
        size: 11,
        color: "#91A2B2",
      },
      xaxis: {
        title: { text: "Longitude (deg)", font: { size: 11, color: "#91A2B2" } },
        gridcolor: "rgba(145, 162, 178, 0.12)",
        tickformat: ".5f",
      },
      yaxis: {
        title: { text: "Latitude (deg)", font: { size: 11, color: "#91A2B2" } },
        gridcolor: "rgba(145, 162, 178, 0.12)",
        tickformat: ".5f",
        scaleanchor: "x",
        scaleratio: 1,
      },
      legend: {
        orientation: "h",
        x: 0,
        y: 1.08,
        font: { size: 10, color: "#E6EDF3" },
      },
      hovermode: "closest",
    };

    void Plotly.react(el, traces, layout, {
      responsive: true,
      displaylogo: false,
    });
    initializedRef.current = true;
  }, [hasValidCoords, latSeries, lonSeries, replayTimeSec]);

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

  if (!hasValidCoords || !latSeries || !lonSeries) {
    return (
      <div className="empty-state">
        Valid GPS latitude/longitude coordinates are not available in this flight log. No route
        is fabricated.
      </div>
    );
  }

  return (
    <div className="plot-frame plot-frame-focused">
      <div className="plot-frame-header">
        <div>
          <h3 className="plot-title">Recorded GPS Ground Track (2D Coordinates)</h3>
          <p className="plot-meta mono-num">
            Source: {latSeries.source_topic} / {lonSeries.source_topic} ·{" "}
            {latSeries.t_sec.length.toLocaleString()} recorded fixes · No fabricated points
          </p>
        </div>
        <span className="plot-unit-badge mono-num">deg</span>
      </div>
      <div ref={containerRef} className="plotly-canvas plotly-focused" />
    </div>
  );
}
