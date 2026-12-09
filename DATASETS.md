# Dataset Provenance & Preprocessing

All bundled sample logs in `data_samples/` are publicly distributed test fixtures from the official **PX4/pyulog** repository (`https://github.com/PX4/pyulog/tree/main/test`), which is licensed under the **BSD 3-Clause License**.

| File | Origin | Hardware / Simulation | License | Retrieval Date | Size | Duration / Notes |
|---|---|---|---|---|---|---|
| `data_samples/px4_sitl_events_sample.ulg` | `PX4/pyulog/test/sample_px4_events.ulg` | **PX4 SITL Simulation** (`ver_hw: PX4_SITL`, `sys_os_name: Linux`) | BSD-3-Clause | 2026-12-09 | 1.5 MB | ~31.14 s; contains `battery_status` (4S LiPo, 15.75–16.20 V), `vehicle_gps_position` (`latitude_deg`/`longitude_deg`/`altitude_msl_m`), `vehicle_global_position`, `vehicle_local_position`, and `vehicle_attitude`. |
| `data_samples/px4_cubeorange_sample.ulg` | `PX4/pyulog/test/sample_log_small.ulg` | **Bench/Hardware Log** (`ver_hw: CUBEPILOT_CUBEORANGE`, `NuttX`, PX4 `v1.11.2`) | BSD-3-Clause | 2026-12-09 | 900 KB | Truncated/shortened test log (topic data spans ~0.01–6.51 s; header `last_timestamp` spans 1174.06 s). Demonstrates multi-instance `battery_status` (`multi_id=0,1`) and legacy integer-scaled GPS fields (`lat`/`lon` in `1e-7 deg`, `alt` in `mm`). Not labeled as an in-flight airworthiness dataset. |

## Preprocessing & Telemetry Integrity Rules
- Raw `.ulg` files are stored unmodified; no pre-filtering or artificial resampling is baked into `data_samples/`.
- At parse time (`backend/app/parser.py`):
  - **Time Base Normalization:** Every topic preserves its own native `timestamp` array (`uint64` microseconds). Normalized time is `t_sec = (timestamp_us - start_timestamp_us) / 1e6`.
  - **Monotonicity Guard:** Non-monotonic or duplicate timestamps (`dt <= 0`) per topic are counted and filtered before rate calculations.
  - **Unit Conversions (Raw -> Display):**
    - `vehicle_local_position.z` (`m`, NED Down) -> `altitude_m = -z` (`m`, local Up above origin).
    - `vehicle_local_position.vx, vy` (`m/s`) -> `ground_speed_mps = hypot(vx, vy)` (`m/s`).
    - `vehicle_gps_position`: supports both modern (`latitude_deg`, `longitude_deg`, `altitude_msl_m`) and legacy (`lat * 1e-7 -> deg`, `lon * 1e-7 -> deg`, `alt * 1e-3 -> m`) schemas.
    - `vehicle_attitude.q[0..3]` (Hamilton quaternion `w, x, y, z`) -> `roll_deg`, `pitch_deg`, `yaw_deg` (degrees, `[-180, 180]`).
    - `battery_status.voltage_v` (`V`), `current_a` (`A`), `remaining` (`0..1 -> %`).
  - **Derived Rates:** Vertical rate (`d(alt)/dt`) and ground-speed acceleration (`d(speed)/dt`) are computed using actual elapsed `dt` between consecutive valid samples (guarding against `dt < 1e-3 s`), never by row count.
  - **No Fabrication:** Missing topics or fields are reported as `available: false` and excluded from charts and anomaly triggers.

## Additional Public Logs (Optional Local Exploration)
Users running the application locally can download additional real-flight and simulation `.ulg` logs from [PX4 Flight Review](https://logs.px4.io/browse) (public logs are typically shared under CC-BY 4.0 by their uploaders) and upload them via the dashboard (10 MB upload limit by default). Check each individual log's license and flight/simulation notes on Flight Review before redistributing.
