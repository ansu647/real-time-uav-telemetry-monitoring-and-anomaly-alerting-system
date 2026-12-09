"""Typed Pydantic schemas for parsed PX4 ULog telemetry, rules, and API responses."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RuleThresholds(BaseModel):
    """Configurable illustrative thresholds for rule-based anomaly indicators."""

    low_battery_voltage_v: float = Field(
        default=14.4,
        ge=0.0,
        le=100.0,
        description="Illustrative low battery voltage threshold in Volts (e.g., 4S LiPo ~3.6V/cell).",
    )
    gps_gap_max_sec: float = Field(
        default=1.0,
        gt=0.0,
        le=60.0,
        description="Maximum allowed elapsed time (seconds) between consecutive GPS messages.",
    )
    max_alt_rate_mps: float = Field(
        default=5.0,
        gt=0.0,
        le=100.0,
        description="Maximum absolute vertical climb/descent rate-of-change in m/s.",
    )
    max_speed_rate_mps2: float = Field(
        default=8.0,
        gt=0.0,
        le=100.0,
        description="Maximum absolute horizontal ground-speed rate-of-change in m/s^2.",
    )


class TopicInfo(BaseModel):
    """Metadata describing a single ULog topic instance present in the log."""

    name: str
    multi_id: int
    sample_count: int
    sampling_rate_hz: float | None = None
    duration_sec: float
    fields: list[str]
    non_monotonic_dropped: int = 0


class ChannelAvailability(BaseModel):
    """Availability and unit conversion details for a normalized telemetry channel."""

    channel_id: str
    label: str
    unit: str
    source_topic: str | None = None
    source_unit: str | None = None
    available: bool
    sample_count: int = 0
    interpolated: bool = False
    is_derived: bool = False
    notes: str = ""


class ChannelSeries(BaseModel):
    """Time-series data preserving the topic's native timestamps (seconds from log start)."""

    channel_id: str
    label: str
    unit: str
    source_topic: str
    source_unit: str
    t_sec: list[float]
    values: list[float]
    interpolated: bool = False
    is_derived: bool = False
    downsampled: bool = False
    original_count: int


class AnomalyAlert(BaseModel):
    """A single explainable rule-based anomaly indicator (review candidate)."""

    alert_id: str
    rule_id: str
    rule_name: str
    severity: Literal["warning", "critical"]
    channel: str
    t_sec: float
    observed_value: float
    threshold_value: float
    unit: str
    explanation: str


class RuleEvaluationSummary(BaseModel):
    """Summary of one rule's outcome, distinguishing unavailable topics from normal/alert."""

    rule_id: str
    rule_name: str
    channel: str
    status: Literal["ok", "alert", "not_available"]
    configured_threshold: float
    unit: str
    alert_count: int
    explanation: str


class FlightMetadata(BaseModel):
    """Summary metadata stored for an analyzed flight log."""

    flight_id: str
    file_name: str
    source_type: Literal["sample", "uploaded"]
    source_label: str
    is_simulated: bool | None = None
    hardware_name: str | None = None
    firmware_branch: str | None = None
    os_name: str | None = None
    duration_sec: float
    data_span_sec: float
    topic_count: int
    available_channels: list[str]
    non_monotonic_total: int = 0
    alert_count: int = 0
    created_at: str


class FlightDetailResponse(BaseModel):
    """Complete parsed response for a single flight log."""

    metadata: FlightMetadata
    topics: list[TopicInfo]
    channels: list[ChannelAvailability]
    series: dict[str, ChannelSeries]
    rule_summaries: list[RuleEvaluationSummary]
    alerts: list[AnomalyAlert]
    thresholds: RuleThresholds
    telemetry_notes: list[str]


class SampleDatasetDescriptor(BaseModel):
    """Metadata for a bundled public sample log."""

    sample_id: str
    file_name: str
    title: str
    description: str
    source_url: str
    license_name: str
    is_simulated: bool
    size_bytes: int


class HealthResponse(BaseModel):
    """Lightweight health check payload for local and Render Free monitoring."""

    status: Literal["ok"]
    app_title: str
    public_demo_mode: bool
    allow_remote_uploads: bool
    max_upload_mb: int
