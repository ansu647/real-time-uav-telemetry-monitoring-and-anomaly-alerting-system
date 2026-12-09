# Phase 6 Plan — Avionics Flight-Data Console Redesign

## Baseline Diagnosis
- `baseline-desktop.png` and `baseline-mobile.png` showed generic dark SaaS dashboard patterns: 5 equal-width top KPI cards, rounded card stacks, no subsystem channel browser, no avionics instrument readout rail, and a plain range slider inside a regular card for replay.
- Charts started too far down the viewport instead of occupying the dominant central focus.

## Target Design & Components
1. **Design Tokens (`frontend/src/styles/app.css`):** Deep graphite-navy (`#0B1219`), instrument charcoal (`#111C26`), sunken telemetry wells (`#091017`), hairline 1px dividers, sharp instrument radii (`3px`–`4px`), cyan (`#36C5D8`) active trace, amber (`#E5A642`) caution, red (`#E05B5B`) critical, nominal green (`#3FB984`), tabular monospace readouts.
2. **Mission Header & Strip:** Exact title, post-flight subtitle, persistent `POST-FLIGHT · READ-ONLY` badge, `.ulg` selector/upload, bundled sample quick-switchers, and derived single-line mission context strip.
3. **Replay Transport Rail (`ReplayTransport.tsx`):** Persistent horizontal transport bar with Play/Pause, Reset, +/-0.5s step, speed selector, time ruler ticks, clickable anomaly alert markers on the timeline, and `RECORDED LOG REPLAY · OFFLINE` status.
4. **3-Rail Console (`ChannelBrowser.tsx`, `PlotlyChart.tsx`, `GpsTrackChart.tsx`, `InstrumentRail.tsx`):**
   - Left rail: subsystem-grouped channel browser with trace swatch, unit, sample count, `NOT IN LOG` distinction, and CSV export.
   - Center workspace: dominant time-series plot stack with color+dash accessibility, Focus/Expand per chart, accessible stats summary, optional recorded GPS Ground Track view when coordinates exist, plus Anomaly Investigation and Topics & Unit Audit tabs.
   - Right rail: 4 primary avionics readouts + compact secondary telemetry stack + active alert context near the replay cursor.
