import type {
  FlightDetailResponse,
  FlightMetadata,
  HealthResponse,
  RuleThresholds,
  SampleDatasetDescriptor,
} from "../types/telemetry";

async function requestJson<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init);
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload?.detail) {
        message = payload.detail;
      }
    } catch {
      // Fall back to HTTP status text when response body is not JSON.
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}

export function getHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health");
}

export function listSamples(): Promise<SampleDatasetDescriptor[]> {
  return requestJson<SampleDatasetDescriptor[]>("/api/samples");
}

export function loadSample(
  sampleId: string,
  thresholds?: RuleThresholds
): Promise<FlightDetailResponse> {
  return requestJson<FlightDetailResponse>(`/api/samples/${encodeURIComponent(sampleId)}/load`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: thresholds ? JSON.stringify(thresholds) : undefined,
  });
}

export function listFlights(): Promise<FlightMetadata[]> {
  return requestJson<FlightMetadata[]>("/api/flights");
}

export function getFlight(flightId: string): Promise<FlightDetailResponse> {
  return requestJson<FlightDetailResponse>(`/api/flights/${encodeURIComponent(flightId)}`);
}

export function uploadUlogFile(
  file: File,
  thresholds: RuleThresholds
): Promise<FlightDetailResponse> {
  const params = new URLSearchParams({
    low_battery_voltage_v: String(thresholds.low_battery_voltage_v),
    gps_gap_max_sec: String(thresholds.gps_gap_max_sec),
    max_alt_rate_mps: String(thresholds.max_alt_rate_mps),
    max_speed_rate_mps2: String(thresholds.max_speed_rate_mps2),
  });
  const formData = new FormData();
  formData.append("file", file);

  return requestJson<FlightDetailResponse>(`/api/flights/upload?${params.toString()}`, {
    method: "POST",
    body: formData,
  });
}

export function evaluateFlightRules(
  flightId: string,
  thresholds: RuleThresholds
): Promise<FlightDetailResponse> {
  return requestJson<FlightDetailResponse>(
    `/api/flights/${encodeURIComponent(flightId)}/evaluate`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(thresholds),
    }
  );
}

export function deleteFlight(flightId: string): Promise<{ status: string; flight_id: string }> {
  return requestJson<{ status: string; flight_id: string }>(
    `/api/flights/${encodeURIComponent(flightId)}`,
    { method: "DELETE" }
  );
}

export function buildCsvExportUrl(flightId: string, channels: string[]): string {
  const params = new URLSearchParams({ channels: channels.join(",") });
  return `/api/flights/${encodeURIComponent(flightId)}/export.csv?${params.toString()}`;
}
