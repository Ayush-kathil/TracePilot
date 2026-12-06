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

export interface AnomalyItem {
  id: string;
  service_id: string;
  service_name: string;
  metric_name: string;
  detector_type: string;
  observed_value: number;
  expected_value: number;
  deviation_magnitude: number;
  severity: string;
  confidence: number | null;
  confidence_rationale: string;
  detected_at: string;
  evidence_refs: Array<Record<string, unknown>>;
  detection_metadata: Record<string, unknown>;
  is_simulated: boolean;
  incident_id: string | null;
}

export interface DetectionExecution {
  id: string;
  trigger: string;
  include_simulated: boolean;
  services_scanned: number;
  rules_evaluated: number;
  anomalies_created: number;
  incidents_affected: number;
  errors_count: number;
  duration_ms: number;
  started_at: string;
  completed_at: string | null;
}

export interface IncidentOverviewStats {
  total_active: number;
  open_count: number;
  acknowledged_count: number;
  investigating_count: number;
  resolved_count: number;
  closed_count: number;
  critical_active: number;
  high_active: number;
  recent_anomalies_count: number;
}

export interface IncidentSummary {
  id: string;
  title: string;
  service_id: string;
  service_name: string;
  signal_name: string;
  severity: string;
  status: string;
  assigned_to_id: string | null;
  assigned_to_email: string | null;
  anomaly_count: number;
  first_detected_at: string;
  last_detected_at: string;
  updated_at: string;
  is_simulated: boolean;
}

export interface IncidentEventItem {
  id: string;
  incident_id: string;
  event_type: string;
  actor_id: string | null;
  from_status: string | null;
  to_status: string | null;
  message: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface IncidentNoteItem {
  id: string;
  incident_id: string;
  author_id: string | null;
  author_email: string;
  content: string;
  created_at: string;
}

export interface IncidentDetail {
  id: string;
  title: string;
  description: string;
  service_id: string;
  service_name: string;
  signal_name: string;
  severity: string;
  status: string;
  dedup_key: string;
  assigned_to_id: string | null;
  assigned_to_email: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  resolution_summary: string;
  first_detected_at: string;
  last_detected_at: string;
  correlation_metadata: Record<string, unknown>;
  is_simulated: boolean;
  created_at: string;
  updated_at: string;
  anomalies: AnomalyItem[];
  events: IncidentEventItem[];
  notes: IncidentNoteItem[];
}

export interface InvestigationStepItem {
  id: string;
  step_index: number;
  step_name: string;
  status: string;
  summary: string;
  tool_calls: number;
  duration_ms: number;
  created_at: string;
}

export interface InvestigationEvidenceItem {
  id: string;
  evidence_type: string;
  source_record_id: string;
  service_name: string;
  timestamp: string;
  attributes: Record<string, unknown>;
  relevance_explanation: string;
  retrieval_method: string;
  relevance_score: number;
}

export interface InvestigationFindingItem {
  id: string;
  category: string;
  title: string;
  description: string;
  supporting_evidence_ids: string[];
  contradicting_evidence_ids: string[];
  confidence: number | null;
  rank: number;
}

export interface InvestigationRootCauseItem {
  id: string;
  hypothesis: string;
  affected_component: string;
  supporting_evidence_ids: string[];
  contradicting_evidence_ids: string[];
  reasoning_summary: string;
  confidence_category: string;
  confidence_score: number;
  validation_required: string;
  rank: number;
}

export interface InvestigationSummary {
  id: string;
  incident_id: string;
  status: string;
  mode: string;
  provider_name: string;
  model_name: string;
  summary: string;
  step_count: number;
  tool_call_count: number;
  llm_call_count: number;
  duration_ms: number;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface InvestigationDetail extends InvestigationSummary {
  observed_symptoms: string[];
  affected_services: string[];
  contributing_factors: string[];
  recommended_steps: string[];
  uncertainty_notes: string;
  error_message: string;
  steps: InvestigationStepItem[];
  evidence: InvestigationEvidenceItem[];
  findings: InvestigationFindingItem[];
  root_causes: InvestigationRootCauseItem[];
}

export interface KnowledgeDocumentItem {
  id: string;
  title: string;
  filename: string;
  content_type: string;
  service_name: string;
  sha256: string;
  size_bytes: number;
  chunk_count: number;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeSearchHitItem {
  chunk_id: string;
  document_id: string;
  document_title: string;
  filename: string;
  service_name: string;
  chunk_index: number;
  score: number;
  content: string;
}

export interface RemediationApprovalItem {
  id: string;
  proposal_id: string;
  approver_id: string;
  approver_email: string;
  decision: string;
  reason: string;
  decided_at: string;
}

export interface RemediationExecutionItem {
  id: string;
  proposal_id: string;
  idempotency_key: string;
  action_name: string;
  target_service: string;
  status: string;
  output_summary: string;
  error_message: string;
  started_at: string;
  completed_at: string | null;
  duration_ms: number;
}

export interface RecoveryObservationItem {
  id: string;
  metric_name: string;
  baseline_value: number | null;
  observed_value: number | null;
  threshold: number;
  passed: boolean;
  observed_at: string;
}

export interface RecoveryVerificationItem {
  id: string;
  proposal_id: string;
  execution_id: string | null;
  service_name: string;
  status: string;
  baseline_metrics: Record<string, number>;
  post_metrics: Record<string, number>;
  healthy_observations: number;
  required_observations: number;
  evaluation_summary: string;
  verified_at: string | null;
  observations: RecoveryObservationItem[];
}

export interface RemediationEventItem {
  id: string;
  proposal_id: string;
  event_type: string;
  message: string;
  created_at: string;
}

export interface DetectionRuleItem {
  id: string;
  name: string;
  service_name: string;
  metric_name: string;
  detector_type: string;
  enabled: boolean;
  warning_threshold: number | null;
  critical_threshold: number | null;
  z_score_threshold: number;
  mad_threshold: number;
  ewma_alpha: number;
  ewma_sigma_limit: number;
  window_size: number;
  min_samples: number;
  cooldown_seconds: number;
}

export interface OrganizationItem {
  id: string;
  name: string;
  slug: string;
  plan: string;
  daily_quota_events: number;
  role: string;
  created_at: string;
}

export interface ProjectItem {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  environment: string;
  description: string;
  is_active: boolean;
  created_at: string;
}

export interface CredentialItem {
  id: string;
  organization_id: string;
  project_id: string;
  name: string;
  description: string;
  key_prefix: string;
  scopes: string;
  is_active: boolean;
  expires_at: string | null;
  revoked_at: string | null;
  last_used_at: string | null;
  ingested_events_count: number;
  created_at: string;
}

export interface CredentialCreatedItem extends CredentialItem {
  plaintext_token: string;
}

export interface ProjectHealthItem {
  project_id: string;
  organization_id: string;
  connected: boolean;
  status: string;
  freshness_window_seconds: number;
  last_telemetry_at: string | null;
  last_heartbeat_at: string | null;
  logs_received: number;
  metrics_received: number;
  traces_received: number;
  total_ingested_events: number;
  daily_usage_events: number;
  daily_quota_events: number;
  failed_requests_count: number;
  active_credentials_count: number;
  connected_services: string[];
  recent_errors: string[];
}

export interface SecurityEventItem {
  id: string;
  event_type: string;
  severity: string;
  detail: string;
  client_ip: string;
  created_at: string;
}

export interface ConnectionVerificationItem {
  project_id: string;
  status: string;
  connected: boolean;
  message: string;
  persisted_signals: Record<string, number>;
  available_signals: string[];
  last_telemetry_at: string | null;
  connected_services: string[];
  recent_errors: string[];
  checked_at: string;
}

export interface IntegrationOverviewItem {
  organization_id: string;
  organization_name: string;
  project_id: string;
  project_name: string;
  project_slug: string;
  environment: string;
  connected: boolean;
  status: string;
  last_telemetry_at: string | null;
  available_signals: string[];
  connected_services: string[];
  active_credentials_count: number;
  total_ingested_events: number;
}

export interface RemediationPolicyItem {
  id: string;
  name: string;
  action_name: string;
  enabled: boolean;
  require_approval: boolean;
  prevent_self_approval: boolean;
  allowed_roles: string[];
  max_executions_per_hour: number;
}

export interface RemediationProposalSummary {
  id: string;
  incident_id: string;
  investigation_id: string | null;
  action_name: string;
  target_service: string;
  risk_category: string;
  risk_score: number;
  status: string;
  expires_at: string;
  created_at: string;
  updated_at: string;
}

export interface RemediationProposalDetail extends RemediationProposalSummary {
  parameters: Record<string, unknown>;
  problem_description: string;
  expected_outcome: string;
  evidence_refs: string[];
  risk_rationale: string;
  required_permissions: string[];
  preconditions: string[];
  verification_criteria: Record<string, unknown>;
  rollback_strategy: string;
  approvals: RemediationApprovalItem[];
  executions: RemediationExecutionItem[];
  events: RemediationEventItem[];
  latest_verification: RecoveryVerificationItem | null;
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
      project_id?: string;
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
      project_id?: string;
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
      project_id?: string;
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
  getIncidentOverview: (token: string) =>
    request<IncidentOverviewStats>("/api/v1/incidents/overview", {}, token),
  listIncidents: (
    token: string,
    params: {
      status?: string;
      severity?: string;
      service_name?: string;
      search?: string;
      is_simulated?: boolean;
      limit?: number;
      offset?: number;
    } = {}
  ) =>
    request<PaginatedResponse<IncidentSummary>>(
      `/api/v1/incidents${buildQuery(params)}`,
      {},
      token
    ),
  getIncidentDetail: (token: string, id: string) =>
    request<IncidentDetail>(`/api/v1/incidents/${encodeURIComponent(id)}`, {}, token),
  createIncident: (
    token: string,
    payload: {
      title: string;
      description: string;
      service_name: string;
      severity: string;
    }
  ) =>
    request<IncidentDetail>(
      "/api/v1/incidents",
      { method: "POST", body: JSON.stringify(payload) },
      token
    ),
  acknowledgeIncident: (token: string, id: string) =>
    request<IncidentDetail>(
      `/api/v1/incidents/${encodeURIComponent(id)}/acknowledge`,
      { method: "POST" },
      token
    ),
  updateIncidentStatus: (token: string, id: string, status: string, reason = "") =>
    request<IncidentDetail>(
      `/api/v1/incidents/${encodeURIComponent(id)}/status`,
      { method: "PATCH", body: JSON.stringify({ status, reason }) },
      token
    ),
  addIncidentNote: (token: string, id: string, content: string) =>
    request<IncidentNoteItem>(
      `/api/v1/incidents/${encodeURIComponent(id)}/notes`,
      { method: "POST", body: JSON.stringify({ content }) },
      token
    ),
  resolveIncident: (token: string, id: string, resolutionSummary: string) =>
    request<IncidentDetail>(
      `/api/v1/incidents/${encodeURIComponent(id)}/resolve`,
      {
        method: "POST",
        body: JSON.stringify({ resolution_summary: resolutionSummary }),
      },
      token
    ),
  closeIncident: (token: string, id: string) =>
    request<IncidentDetail>(
      `/api/v1/incidents/${encodeURIComponent(id)}/close`,
      { method: "POST" },
      token
    ),
  listDetections: (
    token: string,
    params: {
      service_name?: string;
      severity?: string;
      limit?: number;
      offset?: number;
    } = {}
  ) =>
    request<PaginatedResponse<AnomalyItem>>(
      `/api/v1/detections${buildQuery(params)}`,
      {},
      token
    ),
  runDetection: (token: string, includeSimulated = true) =>
    request<DetectionExecution>(
      "/api/v1/detection/run",
      {
        method: "POST",
        body: JSON.stringify({ include_simulated: includeSimulated }),
      },
      token
    ),
  startInvestigation: (token: string, incidentId: string) =>
    request<InvestigationDetail>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/investigations`,
      { method: "POST", body: JSON.stringify({ auto_run: true }) },
      token
    ),
  listInvestigations: (token: string, incidentId?: string) =>
    request<PaginatedResponse<InvestigationSummary>>(
      `/api/v1/investigations${buildQuery({ incident_id: incidentId, limit: 50 })}`,
      {},
      token
    ),
  getInvestigationDetail: (token: string, id: string) =>
    request<InvestigationDetail>(`/api/v1/investigations/${encodeURIComponent(id)}`, {}, token),
  listKnowledgeDocuments: (token: string) =>
    request<PaginatedResponse<KnowledgeDocumentItem>>("/api/v1/knowledge/documents", {}, token),
  uploadKnowledgeDocument: async (
    token: string,
    file: File,
    title: string,
    serviceName: string
  ): Promise<KnowledgeDocumentItem> => {
    const form = new FormData();
    form.append("file", file);
    if (title.trim()) form.append("title", title.trim());
    form.append("service_name", serviceName.trim() || "*");
    const res = await fetch(`${API_BASE}/api/v1/knowledge/documents`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    });
    if (!res.ok) {
      let detail = `Upload failed (${res.status})`;
      try {
        const body = (await res.json()) as { detail?: string };
        if (body.detail) detail = body.detail;
      } catch {
        // ignore
      }
      throw new ApiError(res.status, detail);
    }
    return (await res.json()) as KnowledgeDocumentItem;
  },
  deleteKnowledgeDocument: async (token: string, id: string): Promise<void> => {
    const res = await fetch(`${API_BASE}/api/v1/knowledge/documents/${encodeURIComponent(id)}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      throw new ApiError(res.status, `Delete failed (${res.status})`);
    }
  },
  searchKnowledge: (token: string, query: string, serviceName?: string) =>
    request<KnowledgeSearchHitItem[]>(
      "/api/v1/knowledge/search",
      {
        method: "POST",
        body: JSON.stringify({ query, service_name: serviceName || undefined, top_k: 5 }),
      },
      token
    ),
  listRemediations: (token: string, incidentId?: string, status?: string) =>
    request<PaginatedResponse<RemediationProposalSummary>>(
      `/api/v1/remediations${buildQuery({ incident_id: incidentId, status, limit: 50 })}`,
      {},
      token
    ),
  getRemediationDetail: (token: string, id: string) =>
    request<RemediationProposalDetail>(`/api/v1/remediations/${encodeURIComponent(id)}`, {}, token),
  createRemediation: (token: string, incidentId: string) =>
    request<RemediationProposalDetail>(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/remediations`,
      { method: "POST", body: JSON.stringify({ auto_submit: true }) },
      token
    ),
  approveRemediation: (token: string, id: string, reason = "") =>
    request<RemediationProposalDetail>(
      `/api/v1/remediations/${encodeURIComponent(id)}/approve`,
      { method: "POST", body: JSON.stringify({ reason }) },
      token
    ),
  rejectRemediation: (token: string, id: string, reason: string) =>
    request<RemediationProposalDetail>(
      `/api/v1/remediations/${encodeURIComponent(id)}/reject`,
      { method: "POST", body: JSON.stringify({ reason }) },
      token
    ),
  executeRemediation: (token: string, id: string) =>
    request<RemediationExecutionItem>(
      `/api/v1/remediations/${encodeURIComponent(id)}/execute`,
      { method: "POST", body: JSON.stringify({}) },
      token
    ),
  verifyRemediation: (token: string, id: string) =>
    request<RecoveryVerificationItem>(
      `/api/v1/remediations/${encodeURIComponent(id)}/verify`,
      { method: "POST" },
      token
    ),
  rollbackRemediation: (token: string, id: string) =>
    request<Record<string, unknown>>(
      `/api/v1/remediations/${encodeURIComponent(id)}/rollback`,
      { method: "POST" },
      token
    ),
  listDetectionRules: (token: string) =>
    request<DetectionRuleItem[]>("/api/v1/detection/rules", {}, token),
  updateDetectionRule: (token: string, id: string, enabled: boolean) =>
    request<DetectionRuleItem>(
      `/api/v1/detection/rules/${encodeURIComponent(id)}`,
      { method: "PUT", body: JSON.stringify({ enabled }) },
      token
    ),
  listRemediationPolicies: (token: string) =>
    request<RemediationPolicyItem[]>("/api/v1/remediation/policies", {}, token),
  updateRemediationPolicy: (
    token: string,
    id: string,
    updates: { enabled?: boolean; require_approval?: boolean; prevent_self_approval?: boolean }
  ) =>
    request<RemediationPolicyItem>(
      `/api/v1/remediation/policies/${encodeURIComponent(id)}`,
      { method: "PUT", body: JSON.stringify(updates) },
      token
    ),
  purgeRetention: (token: string, retentionHours: number) =>
    request<{ deleted_logs: number; deleted_metrics: number; deleted_spans: number; retention_hours: number }>(
      `/api/v1/telemetry/retention/purge${buildQuery({ retention_hours: retentionHours })}`,
      { method: "POST" },
      token
    ),
  listOrganizations: (token: string) =>
    request<OrganizationItem[]>("/api/v1/organizations", {}, token),
  createOrganization: (token: string, payload: { name: string; slug?: string }) =>
    request<OrganizationItem>(
      "/api/v1/organizations",
      { method: "POST", body: JSON.stringify(payload) },
      token
    ),
  listProjects: (token: string, orgId: string) =>
    request<ProjectItem[]>(`/api/v1/organizations/${encodeURIComponent(orgId)}/projects`, {}, token),
  createProject: (
    token: string,
    orgId: string,
    payload: { name: string; environment: string; description: string }
  ) =>
    request<ProjectItem>(
      `/api/v1/organizations/${encodeURIComponent(orgId)}/projects`,
      { method: "POST", body: JSON.stringify(payload) },
      token
    ),
  getProjectHealth: (token: string, projectId: string) =>
    request<ProjectHealthItem>(`/api/v1/projects/${encodeURIComponent(projectId)}/health`, {}, token),
  listCredentials: (token: string, projectId: string) =>
    request<CredentialItem[]>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/credentials`,
      {},
      token
    ),
  createCredential: (
    token: string,
    projectId: string,
    payload: { name: string; description: string; expires_in_days?: number }
  ) =>
    request<CredentialCreatedItem>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/credentials`,
      { method: "POST", body: JSON.stringify(payload) },
      token
    ),
  rotateCredential: (token: string, projectId: string, credId: string, expiresInDays = 90) =>
    request<CredentialCreatedItem>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/credentials/${encodeURIComponent(credId)}/rotate`,
      { method: "POST", body: JSON.stringify({ expires_in_days: expiresInDays }) },
      token
    ),
  revokeCredential: (token: string, projectId: string, credId: string) =>
    request<CredentialItem>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/credentials/${encodeURIComponent(credId)}/revoke`,
      { method: "POST" },
      token
    ),
  listProjectSecurityEvents: (token: string, projectId: string) =>
    request<SecurityEventItem[]>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/security-events`,
      {},
      token
    ),
  verifyProjectConnection: (token: string, projectId: string) =>
    request<ConnectionVerificationItem>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/verify-connection`,
      { method: "POST" },
      token
    ),
  listIntegrationsOverview: (token: string) =>
    request<IntegrationOverviewItem[]>("/api/v1/integrations/overview", {}, token),
};
