/**
 * Typed REST client for TracePilot backend APIs.
 */

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export interface HealthStatus {
  status: string;
  app: string;
  environment: string;
  database: string;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: string[];
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface ServiceItem {
  id: string;
  name: string;
  environment: string;
  owner_team: string;
  tier: string;
  health_status: string;
  description: string;
  created_at: string;
  updated_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface LogRecord {
  id: string;
  service_id: string;
  service_name: string;
  environment: string;
  timestamp: string;
  level: string;
  message: string;
  source: string;
  trace_id: string | null;
  span_id: string | null;
  attributes: Record<string, unknown>;
  is_simulated: boolean;
}

export interface MetricPoint {
  id: string;
  service_id: string;
  service_name: string;
  environment: string;
  metric_name: string;
  metric_type: string;
  unit: string;
  value: number;
  labels: Record<string, string>;
  timestamp: string;
  is_simulated: boolean;
}

export interface TraceSummary {
  trace_id: string;
  root_service: string;
  root_operation: string;
  services: string[];
  span_count: number;
  error_count: number;
  start_time: string;
  total_duration_ms: number;
  is_simulated: boolean;
}

export interface TraceSpan {
  id: string;
  trace_id: string;
  span_id: string;
  parent_span_id: string | null;
  service_id: string;
  service_name: string;
  environment: string;
  operation_name: string;
  start_time: string;
  end_time: string;
  duration_ms: number;
  status: string;
  attributes: Record<string, unknown>;
  is_simulated: boolean;
}

export interface TraceDetail {
  trace_id: string;
  services: string[];
  span_count: number;
  error_count: number;
  start_time: string;
  total_duration_ms: number;
  is_simulated: boolean;
  spans: TraceSpan[];
}

export interface ScenarioInfo {
  name: string;
  title: string;
  description: string;
  default_duration_seconds: number;
  severity: string;
  affected_services: string[];
}

export interface SimulatorStatus {
  running: boolean;
  mode: string;
  active_scenario: string | null;
  execution_id: string | null;
  intensity: number;
  ticks_emitted: number;
  last_error: string | null;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // keep default error message
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export const api = {
  health: () => request<HealthStatus>("/health"),
  login: (email: string, password: string) =>
    request<TokenPair>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (email: string, full_name: string, password: string) =>
    request<UserProfile>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, full_name, password }),
    }),
  me: (token: string) => request<UserProfile>("/api/v1/auth/me", {}, token),
  listServices: (token: string) =>
    request<PaginatedResponse<ServiceItem>>("/api/v1/services", {}, token),
  listLogs: (
    token: string,
    params: {
      service_name?: string;
      level?: string;
      search?: string;
      is_simulated?: boolean;
      limit?: number;
      offset?: number;
    } = {}
  ) =>
    request<PaginatedResponse<LogRecord>>(
      `/api/v1/telemetry/logs${buildQuery(params)}`,
      {},
      token
    ),
  listMetrics: (
    token: string,
    params: {
      service_name?: string;
      metric_name?: string;
      is_simulated?: boolean;
      limit?: number;
      offset?: number;
    } = {}
  ) =>
    request<PaginatedResponse<MetricPoint>>(
      `/api/v1/telemetry/metrics${buildQuery(params)}`,
      {},
      token
    ),
  listTraces: (
    token: string,
    params: {
      service_name?: string;
      status?: string;
      is_simulated?: boolean;
      limit?: number;
      offset?: number;
    } = {}
  ) =>
    request<PaginatedResponse<TraceSummary>>(
      `/api/v1/telemetry/traces${buildQuery(params)}`,
      {},
      token
    ),
  getTraceDetail: (token: string, traceId: string) =>
    request<TraceDetail>(`/api/v1/telemetry/traces/${encodeURIComponent(traceId)}`, {}, token),
  listScenarios: (token: string) =>
    request<ScenarioInfo[]>("/api/v1/simulator/scenarios", {}, token),
  getSimulatorStatus: (token: string) =>
    request<SimulatorStatus>("/api/v1/simulator/status", {}, token),
  triggerScenario: (token: string, name: string, durationSeconds = 30, intensity = 1.5) =>
    request<SimulatorStatus>(
      `/api/v1/simulator/scenarios/${encodeURIComponent(name)}/trigger`,
      {
        method: "POST",
        body: JSON.stringify({ duration_seconds: durationSeconds, intensity }),
      },
      token
    ),
  stopSimulator: (token: string) =>
    request<SimulatorStatus>("/api/v1/simulator/stop", { method: "POST" }, token),
  emitNormalTick: (token: string) =>
    request<Record<string, number>>("/api/v1/simulator/tick", { method: "POST" }, token),
};
