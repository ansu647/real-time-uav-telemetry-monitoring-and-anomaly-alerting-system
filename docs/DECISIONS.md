# Architecture & Engineering Decisions

## ADR-001: Project Title vs. Operational Scope Framing
- **Context:** The project title is `Real-Time UAV Telemetry Monitoring and Anomaly Alerting System`, while the operational scope is strictly read-only post-flight `.ulg` log analysis and recorded-log replay.
- **Decision:** Preserve the exact title across the UI, README, docs, and metadata, while prominently subtitling and labelling all views as **Post-Flight Recorded-Log Analysis & Replay Prototype** (no fake live aircraft state, no live telemetry link).
- **Consequences:** Clear to recruiters and reviewers; avoids misrepresenting a student post-flight tool as a live GCS or certified flight system.

## ADR-002: Backend Architecture (FastAPI + pyulog + SQLite)
- **Decision:** Keep a clean, shallow modular layout under `backend/app/`:
  - `parser.py`: Pure ULog parsing with `pyulog`, unit conversion, timestamp monotonicity checks, and topic extraction.
  - `rules.py`: Configurable, transparent threshold/rate rule engine separated from parsing.
  - `storage.py`: Lightweight parameterized `sqlite3` persistence for flight summaries and alert metadata (no ORM overhead).
  - `exporter.py`: CSV export with formula-injection neutralization.
  - `models.py`: Pydantic v2 typed request/response schemas.
  - `main.py`: FastAPI routes under `/api/*`, `/health`, and static `frontend/dist` SPA serving for single-origin deployment.
- **Alternatives Considered:** Celery/Redis async workers, PostgreSQL, or heavy repository-pattern abstractions. Rejected per MVP constraints (overkill for small `.ulg` logs and incompatible with Render Free single-service limits).

## ADR-003: Telemetry Integrity & Time-Base Normalization
- **Decision:** Keep each PX4 topic on its own native timestamp array (`t_sec = (timestamp_us - flight_start_us) / 1e6`). Never zip disparate topics by array index. Check monotonicity (`dt <= 0`), drop/flag non-monotonic anomalies, compute rates using elapsed `dt` (guarding `dt <= min_dt`), and preserve raw parser units alongside converted SI/standard display units.
- **Interpolation:** Charts plot native topic timestamps directly. Only cross-channel replay readout or optional CSV unified export aligns to a query timestamp via nearest-prior or linear lookup and explicitly marks interpolated/aligned samples.

## ADR-004: Frontend Stack (React + TypeScript + Vite + Plotly.js + Custom CSS)
- **Decision:** Use `plotly.js-dist-min` with a typed React wrapper component instead of `react-plotly.js` (avoids React 19 peer dependency conflicts and keeps bundle predictable), styled with a single dark aerospace instrumentation CSS design system (no Tailwind + secondary UI library duplication).
- **Replay:** Implemented via a client-side `requestAnimationFrame` / interval timer playback cursor synchronized across Plotly chart vertical cursor lines and telemetry readout cards — zero WebSockets.

## ADR-005: Hosting Topology (Single-Origin FastAPI + Vite Dist on Render Free)
- **Decision:** Configure a lean multi-stage `Dockerfile` (Node builds `frontend/dist`, Python 3.12-slim runs FastAPI serving `/api/*` + `frontend/dist`) binding `0.0.0.0:$PORT`.
- **Public Demo Mode Safety:** Bundled small attributed PX4 `.ulg` sample in `data_samples/` works immediately without upload. Bounded `.ulg` uploads (`<= 10 MB`, magic-byte validated) are processed in temporary memory/tempdir and deleted after parsing; Render Free deployments do not rely on SQLite persistence across restarts.
