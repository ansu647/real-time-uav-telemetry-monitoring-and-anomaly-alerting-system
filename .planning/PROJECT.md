# Real-Time UAV Telemetry Monitoring and Anomaly Alerting System

## Overview
A student-level post-flight PX4 `.ulg` flight-log analysis and recorded-log replay prototype. Imports recorded PX4 ULog files, extracts only available telemetry topics while preserving per-topic timestamps and units, visualizes interactive time-series channels, evaluates transparent configurable rule-based anomaly indicators, and supports CSV export and recorded playback.

## Controlling Specification
See `PROJECT_MASTER_PROMPT.md` in the repository root.

## Core Boundaries
- **Safety:** Strictly read-only post-flight log analysis. Never connects to physical UAV hardware, transmits commands, modifies flight logs, or claims airworthiness/flight safety.
- **Stack:** Python 3.12, `pyulog`, `pandas`, `numpy`, `fastapi`, `sqlite3`, `pytest`, React + TypeScript + Vite, Plotly.js.
- **Hosting Target:** Single-origin FastAPI + React `dist` on Render Free Web Service (512 MB RAM, 0.1 CPU, ephemeral filesystem, cold-start aware).
