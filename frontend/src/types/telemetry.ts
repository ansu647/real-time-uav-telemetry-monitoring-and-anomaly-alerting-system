export interface RuleThresholds {
  low_battery_voltage_v: number;
  gps_gap_max_sec: number;
  max_alt_rate_mps: number;
  max_speed_rate_mps2: number;
}

export interface TopicInfo {
  name: string;
  multi_id: number;
  sample_count: number;
  sampling_rate_hz: number | null;
  duration_sec: number;
  fields: string[];
  non_monotonic_dropped: number;
}

export interface ChannelAvailability {
  channel_id: string;
  label: string;
  unit: string;
  source_topic: string | null;
  source_unit: string | null;
  available: boolean;
  sample_count: number;
  interpolated: boolean;
  is_derived: boolean;
  notes: string;
}

export interface ChannelSeries {
  channel_id: string;
  label: string;
  unit: string;
  source_topic: string;
  source_unit: string;
  t_sec: number[];
  values: number[];
  interpolated: boolean;
  is_derived: boolean;
  downsampled: boolean;
  original_count: number;
}

export interface AnomalyAlert {
  alert_id: string;
  rule_id: string;
  rule_name: string;
  severity: "warning" | "critical";
  channel: string;
  t_sec: number;
  observed_value: number;
  threshold_value: number;
  unit: string;
  explanation: string;
}

export interface RuleEvaluationSummary {
  rule_id: string;
  rule_name: string;
  channel: string;
  status: "ok" | "alert" | "not_available";
  configured_threshold: number;
  unit: string;
  alert_count: number;
  explanation: string;
}

export interface FlightMetadata {
  flight_id: string;
  file_name: string;
  source_type: "sample" | "uploaded";
  source_label: string;
  is_simulated: boolean | null;
  hardware_name: string | null;
  firmware_branch: string | null;
  os_name: string | null;
  duration_sec: number;
  data_span_sec: number;
  topic_count: number;
  available_channels: string[];
  non_monotonic_total: number;
  alert_count: number;
  created_at: string;
}

export interface FlightDetailResponse {
  metadata: FlightMetadata;
  topics: TopicInfo[];
  channels: ChannelAvailability[];
  series: Record<string, ChannelSeries>;
  rule_summaries: RuleEvaluationSummary[];
  alerts: AnomalyAlert[];
  thresholds: RuleThresholds;
  telemetry_notes: string[];
}

export interface SampleDatasetDescriptor {
  sample_id: string;
  file_name: string;
  title: string;
  description: string;
  source_url: string;
  license_name: string;
  is_simulated: boolean;
  size_bytes: number;
}

export interface HealthResponse {
  status: "ok";
  app_title: string;
  public_demo_mode: boolean;
  allow_remote_uploads: boolean;
  max_upload_mb: number;
}
