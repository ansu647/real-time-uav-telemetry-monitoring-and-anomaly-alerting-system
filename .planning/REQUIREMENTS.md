# Requirements — Real-Time UAV Telemetry Monitoring and Anomaly Alerting System

- **REQ-01 (Upload & Validation):** Accept `.ulg` upload up to 10 MB; validate extension, size, and ULog magic header (`ULog\x01\x12\x35`); return safe 400/413 errors for invalid/corrupt files.
- **REQ-02 (Graceful ULog Parsing):** Parse via `pyulog`; extract only available topics/fields; never fabricate missing channels.
- **REQ-03 (Telemetry Integrity):** Preserve per-topic timestamps (`t_sec`), check monotonicity, guard `dt <= 0`, convert units explicitly, derive rates via elapsed `dt`, and separate raw vs derived values.
- **REQ-04 (Flight Summary):** Display file name, duration, topic/channel availability, PX4 metadata, and recorded/sample/upload attribution.
- **REQ-05 (Telemetry Visualization):** Interactive time-series charts with channel selection, units, and sensible labels (altitude, ground speed, battery voltage, attitude, GPS).
- **REQ-06 (Explainable Rule Engine):** 4 configurable illustrative rule checks (low battery voltage, GPS timestamp gap, altitude rate-of-change, speed rate-of-change). Distinguish `not_available`, `ok`, and `alert`.
- **REQ-07 (Alert Display):** Show timestamp, channel, observed value, configured threshold/rule, severity, and plain-language explanation ("rule-based indicator / review candidate").
- **REQ-08 (Safe CSV Export):** Export selected parsed telemetry with CSV formula-injection neutralization.
- **REQ-09 (Local Persistence):** Store flight metadata and alert summaries in SQLite using parameterized queries (while ensuring stateless/read-only demo compatibility on ephemeral hosts).
- **REQ-10 (Sample/Demo Mode):** Bundled attributed public PX4 `.ulg` sample loadable without upload, clearly labelled as recorded sample data.
- **REQ-11 (Recorded Replay):** Synchronized client-side playback cursor across charts and telemetry readout cards (no WebSockets).
- **REQ-12 (Deployment & Docs):** `/health`, `0.0.0.0:$PORT`, single-origin `frontend/dist` serving, lean multi-stage `Dockerfile`, CI workflow, `DATASETS.md`, `LEARNING_NOTES.md`, `README.md` with genuine screenshots.
