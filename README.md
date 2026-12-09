# Real-Time UAV Telemetry Monitoring and Anomaly Alerting System

[![CI](https://github.com/ansu647/real-time-uav-telemetry-monitoring-and-anomaly-alerting-system/actions/workflows/ci.yml/badge.svg)](https://github.com/ansu647/real-time-uav-telemetry-monitoring-and-anomaly-alerting-system/actions/workflows/ci.yml)

A student-level post-flight PX4 `.ulg` flight-log analysis and recorded-log replay prototype that parses available telemetry channels, visualizes time-series signals, evaluates configurable rule-based anomaly indicators, and exports formula-safe CSV data.

**Live Demo:** https://uav-telemetry-anomaly-system.onrender.com *(Hosted on Render Free — `512 MB` RAM / `0.1` CPU; spins down after ~15 min idle and wakes in ~60 s; deployed `2026-12-09`. Includes preloaded recorded PX4 sample logs and ephemeral `.ulg` upload up to 10 MB without persistent disk storage.)*

> **Scope & Safety Notice:** This is a read-only post-flight recorded-log analysis and replay prototype—not a live ground control station, flight controller, or certified flight-safety diagnostic system. It never connects to physical UAV hardware or transmits flight commands.

## Screenshots

### Desktop Avionics Flight-Data Console Overview
![Desktop avionics console showing mission context strip, horizontal recorded-log replay transport, left channel browser, central Plotly charts, and right instrument readout rail](docs/screenshots/desktop-overview.png)

### Responsive Mobile / Compact Layout
![Compact responsive avionics console layout stacking mission strip, replay transport, and channel browser without horizontal overflow](docs/screenshots/mobile-detail.png)

## Problem Statement and Intended Use
PX4 autopilot logs (`.ulg` ULog binary files) store multiple asynchronous uORB topics—such as `vehicle_local_position`, `battery_status`, `vehicle_attitude`, and `vehicle_gps_position`—each with different sampling frequencies, coordinate frames, and optional fields. Inspecting raw binary logs or cross-referencing timestamps manually is error-prone for students learning UAV telemetry engineering.

This prototype provides a structured workflow to:
- Inspect which topics and channels are actually present in a recorded `.ulg` file without fabricating missing signals.
- Preserve each topic's native timestamps, check monotonicity, convert units explicitly, and compute derivatives from elapsed time (`dt`).
- Flag transparent, configurable rule-based indicators ("review candidates") alongside plain-language explanations.
- Explore the recorded log via a synchronized client-side playback cursor without needing live hardware.

## Implemented Features vs. Planned Future Work

### Implemented MVP & Recorded Replay
- **ULog Upload & Validation:** Accepts `.ulg` files up to 10 MB (`MAX_UPLOAD_MB`), validates extension, size, and ULog magic header (`ULog\x01\x12\x35`), and deletes temporary upload files immediately after parsing.
- **Graceful `pyulog` Parsing:** Extracts available channels (`altitude_m`, `alt_rate_mps`, `ground_speed_mps`, `speed_rate_mps2`, `battery_voltage_v`, `battery_current_a`, `roll_deg`, `pitch_deg`, `yaw_deg`, `gps_altitude_m`, `gps_satellites`, `gps_fix_type`, `gps_lat_deg`, `gps_lon_deg`) and marks absent topics as unavailable.
- **Telemetry Integrity:** Preserves native timestamps per topic (no cross-topic row zipping), drops non-monotonic/duplicate timestamps (`dt <= 0`), normalizes quaternions to ZYX Euler degrees, converts PX4 NED `z` to local Up (`-z`), and derives rates from actual elapsed `dt`.
- **Interactive Avionics Console & Visualization:** Three-rail ground-control layout with a subsystem-grouped **Channel Browser**, dominant central **Plotly** time-series plots (color + dash differentiation, `Focus` expand mode, `uirevision` zoom preservation, and optional 2D **GPS Ground Track** when valid coordinates exist), and a right-hand **Instrument Readout** stack distinguishing `NOT IN LOG` from measured `0.00` values.
- **Explainable Rule Engine:** 4 configurable illustrative checks (`low_battery_voltage`, `gps_update_gap`, `excessive_alt_rate`, `excessive_speed_rate`) distinguishing `not_available`, `ok`, and `alert`.
- **Recorded Log Replay Transport:** Persistent horizontal offline transport rail (`Play/Pause`, `Reset`, `±0.5s` step, `0.5x`–`5x` speed, time ruler ticks, and clickable alert markers) synchronized across charts and instrument readouts (no WebSockets).
- **Safe CSV Export:** Exports selected channels using the sorted union of native timestamps without silent interpolation, protected against spreadsheet formula injection.
- **Local Metadata Persistence:** Stores flight metadata, parsed payloads, and alert summaries in SQLite using parameterized queries.
- **Bundled Sample Mode:** Pre-seeds two attributed public PX4 `.ulg` logs so visitors can explore charts and rules without uploading a file.

### Future Research Roadmap (Not Implemented)
- Support for additional PX4 topics (`actuator_outputs`, `estimator_status` vibration/innovation flags) and ArduPilot logs.
- 2D/3D GPS flight-path map visualization.
- Multi-flight comparison and rule alert deduplication tuning.
- Statistical anomaly detection after collecting domain-verified datasets.

## Architecture and Data Flow

```text
[.ulg Upload or Bundled Sample]
               │
               ▼
  validate_ulog_bytes()  ──(rejects non-.ulg, >10MB, bad magic bytes)──▶ HTTP 400 / 413
               │
               ▼
   parse_ulog_file() (backend/app/parser.py)
   - Reads pyulog topics independently
   - Drops non-monotonic timestamps (dt <= 0)
   - Explicit unit conversions & elapsed-time rates (dt >= 1e-3 s)
   - Keeps full-resolution series for rules/CSV + chart-decimated series (<= 3000 pts)
               │
               ▼
 evaluate_anomaly_rules() (backend/app/rules.py)
   - Evaluates 4 illustrative threshold/rate rules
   - Separates not_available from ok and alert
               │
       ┌───────┴────────┐
       ▼                ▼
TelemetryStore      FastAPI JSON / CSV
(SQLite metadata)   (/api/flights/*, /export.csv with formula protection)
                        │
                        ▼
           React + Plotly Dashboard
           - Sample switcher & .ulg upload
           - Native-timestamp Plotly charts + alert markers
           - Client-side recorded replay cursor
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [LEARNING_NOTES.md](LEARNING_NOTES.md) for deeper explanations.

## Technologies Used
- **Backend:** Python 3.12, FastAPI, Uvicorn, `pyulog`, NumPy, Pandas, Pydantic v2, SQLite (`sqlite3`)
- **Frontend:** React 19, TypeScript, Vite, `plotly.js-dist-min`, `lucide-react`, custom CSS
- **Testing & Quality:** `pytest`, `httpx` (`TestClient`), `ruff`, `tsc -b`
- **Deployment Target:** Multi-stage `Dockerfile` (Node 22 + Python 3.12-slim) configured for single-origin Render Free Web Service (`0.0.0.0:$PORT`, `/health`)

## Dataset Provenance
All bundled sample logs in `data_samples/` come from the official [PX4/pyulog test suite](https://github.com/PX4/pyulog/tree/main/test) under the **BSD 3-Clause License** (retrieved 2026-12-09).

| Sample File | Type | Size | Notes |
|---|---|---|---|
| `data_samples/px4_sitl_events_sample.ulg` | **PX4 SITL Simulation** (`PX4_SITL`, Linux) | 1.5 MB | 31.14 s; includes `battery_status` (4S LiPo 16.20 V -> 15.75 V), `vehicle_gps_position`, `vehicle_local_position`, and `vehicle_attitude`. |
| `data_samples/px4_cubeorange_sample.ulg` | **Hardware Fixture** (`CUBEPILOT_CUBEORANGE`, NuttX, PX4 v1.11.2) | 900 KB | Truncated test log (topic data spans ~0.01–6.51 s; header span 1174.06 s). Demonstrates multi-instance `battery_status` and legacy `1e-7 deg` / `mm` GPS fields. |

Full provenance and unit-conversion details are documented in [DATASETS.md](DATASETS.md).

## Local Installation and Run Instructions

### Prerequisites
- Python 3.12+
- Node.js 20+ and npm

### 1. Backend Setup
```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
```

### 2. Frontend Build (Single-Origin Mode)
```bash
cd frontend
npm ci
npm run build
cd ..
```

### 3. Run Locally
```bash
./scripts/run_local.sh
# Or directly:
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in your browser. For hot-reload frontend development, run `.venv/bin/uvicorn backend.app.main:app --reload` in one terminal and `cd frontend && npm run dev` in another (`http://localhost:5173`).

## Tests and Verification Results
Executed locally after the final code edit:
- **Backend Lint:** `.venv/bin/ruff check backend tests` -> **Passed** (`All checks passed!`, 0 errors)
- **Backend Tests:** `.venv/bin/pytest -v` -> **17 passed** in 0.49s (covering valid synthetic ULog unit conversions, missing optional topics without fabrication, non-monotonic timestamp filtering, invalid extension/size/magic-header rejection, dense `> 3000`-point full-resolution rule evaluation, rule boundary & critical escalation behavior, formula-safe CSV export, and API/SPA integration endpoints)
- **Frontend Typecheck & Production Build:** `cd frontend && npm run build` (`tsc -b && vite build`) -> **Passed** (0 TypeScript errors; Vite production bundle emitted to `frontend/dist/`)

## Demo Limitations and Local-Only Capabilities
- **Render Free Resource Limits:** Designed for a single Render Free Web Service (512 MB RAM, 0.1 CPU, 750 shared workspace hours/month). Free services spin down after ~15 minutes of inactivity and take ~60 seconds to wake on cold start.
- **Ephemeral Filesystem:** On hosted free-tier deployments, local SQLite state resets on restart/redeploy; bundled public samples are automatically re-seeded at startup.
- **Upload Bounds:** Remote `.ulg` uploads are bounded (`<= 10 MB`), validated by magic bytes, parsed in a temporary directory that is immediately deleted, and never persisted as raw log files. Larger flight logs or persistent local history should be analyzed locally.

## Security, Privacy, and Credits
- **Input & Export Safety:** Server validates `.ulg` extension, byte limit, and `ULog\x01\x12\x35` header; SQLite queries are parameterized; CSV exports neutralize leading `=`, `+`, `-`, `@`, `\t`, `\r`, and `\n` characters to prevent formula injection; CORS is restricted via `CORS_ALLOW_ORIGINS`.
- **No Secrets Committed:** `.env` and `*.db` files are gitignored; `.env.example` contains placeholder defaults only.
- **Credits:** PX4 ULog parsing via [`pyulog`](https://github.com/PX4/pyulog) (BSD-3-Clause); bundled test logs from `PX4/pyulog` (BSD-3-Clause); UI craft guided by [Unslop](https://heydamir.design/unslop) (CC-BY-4.0).
