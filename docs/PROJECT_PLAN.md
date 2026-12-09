# Project Plan — Real-Time UAV Telemetry Monitoring and Anomaly Alerting System

## Plain-Language Data Flow
1. **Input (`.ulg` file or bundled sample):** User selects the bundled public PX4 sample flight or uploads a `.ulg` log (`<= 10 MB`). The backend checks file extension, byte size, and ULog magic header (`ULog\x01\x12\x35`).
2. **Parsing (`pyulog`):** `backend/app/parser.py` reads available topics (`battery_status`, `vehicle_local_position`, `vehicle_global_position`, `vehicle_gps_position`/`sensor_gps`, `vehicle_attitude`), checks timestamp monotonicity, converts timestamps to elapsed seconds from flight start, and converts raw PX4 units (e.g., NED `z` to altitude `-z` in meters, quaternion to roll/pitch/yaw degrees, `1e-7` deg GPS lat/lon to decimal degrees). Absent topics are marked unavailable—never fabricated.
3. **Rule-Based Anomaly Evaluation:** `backend/app/rules.py` runs 4 transparent, configurable rules (low battery voltage, GPS update timestamp gap, excessive vertical altitude rate-of-change, excessive horizontal ground-speed rate-of-change) only on channels that exist in the log. Each alert records timestamp, channel, observed value, threshold, severity, and plain-language explanation.
4. **Storage & API:** Flight metadata and alert summaries are stored in SQLite (`backend/app/storage.py`) via parameterized queries. FastAPI exposes typed JSON endpoints under `/api/*` plus formula-safe CSV export (`/api/flights/{id}/export.csv`) and `/health`.
5. **Visualization & Replay:** The React + TypeScript dashboard fetches parsed series, renders interactive Plotly time-series charts with channel selectors, displays alert tables and rule configuration controls, and provides a recorded-log playback cursor across synchronized charts.

## Milestones & Acceptance Criteria

| Milestone | Scope | Acceptance Criteria | Est. Effort |
|---|---|---|---|
| M1: Project Setup & Sample Dataset | Workspace init, `.venv`, pinned deps, `.gitignore`, `.env.example`, attributed PX4 `.ulg` sample in `data_samples/`, `DATASETS.md` | Dependencies installed; sample `.ulg` verified with `pyulog`; provenance documented | Short |
| M2: ULog Parser & Unit Integrity | `parser.py` + `models.py`: magic header validation, topic discovery, unit conversions, monotonicity checks, rate-of-change via elapsed `dt` | Unit tests pass for valid log, missing topics, non-monotonic timestamps, and malformed/corrupt files | Medium |
| M3: Rule Engine & CSV Export | `rules.py` + `exporter.py`: 4 configurable illustrative rules, `not_available` vs `ok` vs `alert`, formula-safe CSV export | Unit tests pass for normal, boundary, and absent-topic cases, plus CSV injection neutralization | Short |
| M4: FastAPI Backend & SQLite | `storage.py` + `main.py`: upload endpoint, sample loader, flight list/detail, rule re-evaluation, CSV export, `/health`, SPA static serving | API integration tests pass with `TestClient` including error codes (400/413/404) | Medium |
| M5: React + Plotly Dashboard & Replay | Aerospace instrumentation UI, sample/upload flow, flight summary, Plotly charts, alerts + threshold controls, CSV export, recorded replay cursor, Unslop polish | `npm run build` and `tsc` succeed; all visible controls work; clear recorded-data & cold-start notices | Medium |
| M6: Verification, Screenshots & Release Prep | Full pytest + build + Playwright/browser screenshots (`desktop-overview.png`, `mobile-detail.png`), `README.md`, `LEARNING_NOTES.md`, `Dockerfile`, CI workflow, security/code review | All tests pass; genuine screenshots verified; no secrets/artifacts staged; consolidated approval summary ready | Short |
