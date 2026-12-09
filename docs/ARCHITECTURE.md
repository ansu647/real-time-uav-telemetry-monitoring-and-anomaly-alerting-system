# Architecture & Data Flow — Real-Time UAV Telemetry Monitoring and Anomaly Alerting System

## System Overview
The system uses a clean two-layer architecture packaged for single-origin deployment:
- **Backend (`backend/app/`):** FastAPI + `pyulog` + NumPy + SQLite (`sqlite3`).
- **Frontend (`frontend/src/`):** React 19 + TypeScript + Vite + Plotly.js (`plotly.js-dist-min`).

## Data Flow

```text
[.ulg File Upload or Bundled Sample]
               │
               ▼
  validate_ulog_bytes()  ──(rejects non-.ulg, >10MB, bad magic header)──▶ HTTP 400 / 413
               │
               ▼
   parse_ulog_file() (backend/app/parser.py)
   - Reads pyulog datasets independently per topic
   - Enforces monotonic timestamps (drops dt <= 0)
   - Converts units (NED z -> -z, quat -> deg, 1e-7 deg -> deg)
   - Computes rates via elapsed dt (guards dt < 1e-3 s)
               │
               ▼
 evaluate_anomaly_rules() (backend/app/rules.py)
   - Evaluates 4 configurable rules (low battery, GPS gap, |dAlt/dt|, |dSpeed/dt|)
   - Distinguishes not_available vs ok vs alert
               │
       ┌───────┴────────┐
       ▼                ▼
TelemetryStore      FastAPI JSON / CSV
(SQLite metadata)   (/api/flights/*, /export.csv with formula protection)
                        │
                        ▼
           React + Plotly Dashboard
           - Sample selector & .ulg upload
           - Native-timestamp Plotly charts + alert markers
           - Synchronized client-side recorded replay cursor
```

## Module Responsibilities
- `backend/app/models.py`: Typed Pydantic v2 schemas shared across parser, rules, storage, and API responses.
- `backend/app/parser.py`: Pure ULog parsing, unit conversion, and timestamp integrity checks (no HTTP or DB dependencies).
- `backend/app/rules.py`: Transparent rule evaluation separated from parsing logic.
- `backend/app/exporter.py`: Native-timestamp CSV builder with spreadsheet formula-injection sanitization.
- `backend/app/storage.py`: Parameterized `sqlite3` persistence for flight metadata, parsed series, and alerts.
- `backend/app/main.py`: FastAPI routes (`/health`, `/api/samples`, `/api/flights/*`) and optional static `frontend/dist` SPA serving.
