# TracePilot Production Observability & Alerting Guide

## 1. Internal Prometheus Metrics (`/metrics`)

Protected in production via `METRICS_AUTH_TOKEN` (`Authorization: Bearer <token>`). All labels are low-cardinality and never expose customer PII, tokens, or organization IDs.

- `tracepilot_otlp_requests_total{signal, protocol, status}`
- `tracepilot_otlp_events_total{signal, outcome}` (`accepted` | `rejected` | `redacted`)
- `tracepilot_otlp_ingestion_duration_seconds_bucket{signal, le}`
- `tracepilot_otlp_auth_failures_total{reason}`
- `tracepilot_otlp_rate_limited_total`
- `tracepilot_otlp_quota_exceeded_total`
- `tracepilot_otlp_redis_errors_total`
- `tracepilot_otlp_db_errors_total{signal}`
- `tracepilot_detection_cycles_total{status}` (`success` | `error`)

---

## 2. Recommended Alerting Rules (PromQL)

```yaml
- alert: TracePilotHighOtlpErrorRate
  expr: sum(rate(tracepilot_otlp_requests_total{status=~"5..|400"}[5m])) / sum(rate(tracepilot_otlp_requests_total[5m])) > 0.05
  for: 5m

- alert: TracePilotOtlpLatencyP95High
  expr: histogram_quantile(0.95, sum(rate(tracepilot_otlp_ingestion_duration_seconds_bucket[5m])) by (le, signal)) > 0.5
  for: 5m

- alert: TracePilotRedisErrors
  expr: increase(tracepilot_otlp_redis_errors_total[5m]) > 0
  for: 2m

- alert: TracePilotDetectionSchedulerFailing
  expr: increase(tracepilot_detection_cycles_total{status="error"}[10m]) > 0
  for: 5m
```
