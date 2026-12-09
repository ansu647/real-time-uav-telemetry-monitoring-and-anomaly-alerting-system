# Learning Notes — Real-Time UAV Telemetry Monitoring and Anomaly Alerting System

These notes summarize the core UAV/PX4 concepts and engineering choices behind this prototype so they can be explained clearly in an interview or project walkthrough.

## 1. What is PX4 ULog (`.ulg`)?
- **ULog** is the binary logging format used by the PX4 autopilot stack to record uORB publish/subscribe topics (e.g., `vehicle_local_position`, `battery_status`, `vehicle_attitude`, `vehicle_gps_position`).
- A ULog file starts with a 7-byte magic header (`ULog\x01\x12\x35`), file version byte, and a 64-bit `start_timestamp` in microseconds (`us`), followed by message **definitions** (`F` format definitions, `I` hardware/software info, `P` parameters) and the **data section** (`A` topic subscriptions, `D` binary data packets).
- We use `pyulog` to decode the binary messages into NumPy arrays per topic without manually writing binary format parsers.

## 2. Why We Never Zip Different Topics by Row Index
- Each PX4 topic publishes at its **own asynchronous sampling rate**: for example, `vehicle_attitude` might log at 20–100 Hz while `battery_status` logs at 5 Hz and `vehicle_gps_position` logs at 5–20 Hz.
- Zipping arrays by row index (`battery[i]` paired with `attitude[i]`) would silently align unrelated points in time.
- Instead, `backend/app/parser.py` preserves each topic's own `timestamp` array, normalizes it to elapsed seconds (`t_sec = (timestamp_us - start_us) / 1e6`), and drops non-monotonic or duplicate timestamps (`dt <= 0`) per topic.

## 3. Explicit Coordinate Frames & Unit Conversions
- **NED Altitude (`vehicle_local_position.z`):** PX4 uses North-East-Down (NED), where `+z` points downward into the ground. We convert to local Up altitude via `altitude_m = -z` so climb is positive.
- **Attitude Quaternions (`vehicle_attitude.q[0..3]`):** PX4 stores orientation as a Hamilton quaternion `(w, x, y, z)`. We convert to aerospace ZYX Euler angles (`roll_deg`, `pitch_deg`, `yaw_deg`) in degrees for human readability.
- **Legacy vs. Modern GPS Schemas:** Older PX4 logs store `lat`/`lon` in `1e-7 deg` integers and `alt` in millimeters (`mm`), whereas newer PX4 logs provide `latitude_deg`, `longitude_deg`, and `altitude_msl_m` floats. Our parser handles both explicitly and records the exact source unit in `ChannelAvailability`.
- **Rates from Elapsed Time (`dt`):** Vertical rate (`dAlt/dt`) and ground-speed rate (`dSpeed/dt`) divide consecutive value differences by actual elapsed `dt` (guarding `dt >= 1e-3 s`), never by sample count.

## 4. Explainable Rule-Based Indicators vs. Certified Limits
- Each of the 4 rules (`low_battery_voltage`, `gps_update_gap`, `excessive_alt_rate`, `excessive_speed_rate`) checks a single clear condition against a user-configurable threshold.
- If a topic is missing from a log (e.g., an indoor bench log with no GPS), the rule reports `not_available` instead of raising a false fault.
- Triggered alerts are labeled as **rule-based indicators / review candidates**, never airworthiness or safety certifications.

## 5. Security & Deployment Considerations
- **Upload Safety:** Server checks `.ulg` extension, byte size (`<= 10 MB`), and ULog magic bytes (`ULog\x01\x12\x35`), parses inside an isolated `tempfile.TemporaryDirectory`, and deletes the uploaded raw `.ulg` immediately after parsing.
- **CSV Formula Injection:** Text fields exported to CSV are sanitized so leading `=`, `+`, `-`, `@`, `\t`, or `\r` characters are prefixed with `'` to prevent spreadsheet formula execution.
- **Single-Origin Render Free Deployment:** FastAPI serves `/api/*`, `/health`, and the compiled Vite React bundle (`frontend/dist`) from one container bound to `0.0.0.0:$PORT`, avoiding CORS complexity and fitting inside Render's 512 MB Free Web Service profile.
