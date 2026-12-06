"""Synthetic telemetry generator for 4 logical microservices and 6 failure scenarios."""

import random
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.simulator.scenarios import LOGICAL_SERVICES


def generate_tick_telemetry(
    *,
    scenario_name: str | None = None,
    intensity: float = 1.0,
    tick_index: int = 0,
    seed: int = 42,
    execution_id: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate one tick of logs, metrics, and distributed trace spans."""
    rng = random.Random(seed + tick_index)  # noqa: S311
    now = datetime.now(UTC)
    trace_id = uuid.uuid4().hex
    root_span_id = uuid.uuid4().hex[:16]
    user_span_id = uuid.uuid4().hex[:16]
    pay_span_id = uuid.uuid4().hex[:16]
    db_span_id = uuid.uuid4().hex[:16]

    base_attrs: dict[str, Any] = {"tick": tick_index}
    if scenario_name:
        base_attrs["scenario"] = scenario_name
    if execution_id:
        base_attrs["execution_id"] = execution_id

    logs: list[dict[str, Any]] = []
    metrics: list[dict[str, Any]] = []
    spans: list[dict[str, Any]] = []

    # Defaults for normal operation
    gateway_ms = round(rng.uniform(22.0, 55.0), 2)
    user_ms = round(rng.uniform(8.0, 22.0), 2)
    pay_ms = round(rng.uniform(15.0, 40.0), 2)
    db_ms = round(rng.uniform(3.0, 12.0), 2)
    gateway_status = "OK"
    pay_status = "OK"
    db_status = "OK"
    error_rate = round(rng.uniform(0.0, 0.01), 4)
    req_rate = round(rng.uniform(45.0, 65.0), 2)
    db_conns = round(rng.uniform(10.0, 25.0), 1)
    mem_bytes = round(rng.uniform(220e6, 280e6), 0)
    cpu_pct = round(rng.uniform(18.0, 35.0), 2)

    if scenario_name == "api_latency_spike":
        gateway_ms = round(rng.uniform(450.0, 950.0) * intensity, 2)
        user_ms = round(rng.uniform(280.0, 600.0) * intensity, 2)
        logs.append(
            {
                "timestamp": now.isoformat(),
                "level": "WARNING",
                "message": f"Slow downstream response from user-service ({user_ms} ms)",
                "service_name": "api-gateway",
                "environment": "simulator",
                "trace_id": trace_id,
                "span_id": root_span_id,
                "attributes": {**base_attrs, "latency_ms": gateway_ms},
                "is_simulated": True,
            }
        )
    elif scenario_name == "http_500_spike":
        gateway_status = "ERROR"
        pay_status = "ERROR"
        error_rate = round(min(0.95, 0.35 * intensity), 4)
        logs.append(
            {
                "timestamp": now.isoformat(),
                "level": "ERROR",
                "message": "HTTP 500 Internal Server Error on POST /api/checkout",
                "service_name": "api-gateway",
                "environment": "simulator",
                "trace_id": trace_id,
                "span_id": root_span_id,
                "attributes": {**base_attrs, "http_status": 500},
                "is_simulated": True,
            }
        )
    elif scenario_name == "memory_spike":
        mem_bytes = round((480e6 + tick_index * 35e6) * intensity, 0)
        gateway_ms = round(gateway_ms * (1.5 + 0.3 * intensity), 2)
        logs.append(
            {
                "timestamp": now.isoformat(),
                "level": "WARNING",
                "message": f"High heap memory utilization detected ({mem_bytes / 1e6:.1f} MB)",
                "service_name": "payment-service",
                "environment": "simulator",
                "trace_id": trace_id,
                "span_id": pay_span_id,
                "attributes": {**base_attrs, "memory_mb": round(mem_bytes / 1e6, 1)},
                "is_simulated": True,
            }
        )
    elif scenario_name == "db_connection_exhaustion":
        db_conns = round(min(100.0, 92.0 + 5.0 * intensity), 1)
        db_ms = round(rng.uniform(800.0, 2000.0) * intensity, 2)
        gateway_ms = round(db_ms + 40.0, 2)
        db_status = "ERROR"
        gateway_status = "ERROR"
        error_rate = round(min(0.8, 0.25 * intensity), 4)
        logs.append(
            {
                "timestamp": now.isoformat(),
                "level": "ERROR",
                "message": "Database connection pool exhausted: timeout acquiring connection",
                "service_name": "database-service",
                "environment": "simulator",
                "trace_id": trace_id,
                "span_id": db_span_id,
                "attributes": {**base_attrs, "active_connections": db_conns},
                "is_simulated": True,
            }
        )
    elif scenario_name == "dependency_failure":
        pay_status = "ERROR"
        gateway_status = "ERROR"
        error_rate = round(min(0.95, 0.45 * intensity), 4)
        logs.extend(
            [
                {
                    "timestamp": now.isoformat(),
                    "level": "CRITICAL",
                    "message": "payment-service upstream unavailable (503 Service Unavailable)",
                    "service_name": "payment-service",
                    "environment": "simulator",
                    "trace_id": trace_id,
                    "span_id": pay_span_id,
                    "attributes": base_attrs,
                    "is_simulated": True,
                },
                {
                    "timestamp": now.isoformat(),
                    "level": "ERROR",
                    "message": "Cascading failure in api-gateway calling payment-service",
                    "service_name": "api-gateway",
                    "environment": "simulator",
                    "trace_id": trace_id,
                    "span_id": root_span_id,
                    "attributes": base_attrs,
                    "is_simulated": True,
                },
            ]
        )
    elif scenario_name == "traffic_surge":
        req_rate = round(rng.uniform(220.0, 380.0) * intensity, 2)
        cpu_pct = round(min(98.0, 68.0 * intensity), 2)
        gateway_ms = round(rng.uniform(140.0, 320.0) * intensity, 2)
        logs.append(
            {
                "timestamp": now.isoformat(),
                "level": "WARNING",
                "message": f"Traffic surge detected: {req_rate} req/s on api-gateway",
                "service_name": "api-gateway",
                "environment": "simulator",
                "trace_id": trace_id,
                "span_id": root_span_id,
                "attributes": {**base_attrs, "requests_per_sec": req_rate},
                "is_simulated": True,
            }
        )
    else:
        logs.extend(
            [
                {
                    "timestamp": now.isoformat(),
                    "level": "INFO",
                    "message": "GET /api/v1/users/profile completed 200 OK",
                    "service_name": "api-gateway",
                    "environment": "simulator",
                    "trace_id": trace_id,
                    "span_id": root_span_id,
                    "attributes": base_attrs,
                    "is_simulated": True,
                },
                {
                    "timestamp": now.isoformat(),
                    "level": "DEBUG",
                    "message": "Executed SELECT user_profile in database-service",
                    "service_name": "database-service",
                    "environment": "simulator",
                    "trace_id": trace_id,
                    "span_id": db_span_id,
                    "attributes": base_attrs,
                    "is_simulated": True,
                },
            ]
        )

    # Metrics for all 4 logical services
    for svc in LOGICAL_SERVICES:
        svc_latency = (
            gateway_ms
            if svc == "api-gateway"
            else user_ms
            if svc == "user-service"
            else pay_ms
            if svc == "payment-service"
            else db_ms
        )
        metrics.extend(
            [
                {
                    "metric_name": "http_request_duration_ms",
                    "service_name": svc,
                    "timestamp": now.isoformat(),
                    "value": svc_latency,
                    "metric_type": "histogram",
                    "unit": "ms",
                    "labels": {"env": "simulator"},
                    "environment": "simulator",
                    "is_simulated": True,
                },
                {
                    "metric_name": "error_rate",
                    "service_name": svc,
                    "timestamp": now.isoformat(),
                    "value": error_rate if svc in ("api-gateway", "payment-service") else 0.0,
                    "metric_type": "gauge",
                    "unit": "ratio",
                    "labels": {"env": "simulator"},
                    "environment": "simulator",
                    "is_simulated": True,
                },
                {
                    "metric_name": "cpu_usage_percent",
                    "service_name": svc,
                    "timestamp": now.isoformat(),
                    "value": cpu_pct,
                    "metric_type": "gauge",
                    "unit": "percent",
                    "labels": {"env": "simulator"},
                    "environment": "simulator",
                    "is_simulated": True,
                },
                {
                    "metric_name": "memory_usage_bytes",
                    "service_name": svc,
                    "timestamp": now.isoformat(),
                    "value": mem_bytes if svc == "payment-service" else 240e6,
                    "metric_type": "gauge",
                    "unit": "bytes",
                    "labels": {"env": "simulator"},
                    "environment": "simulator",
                    "is_simulated": True,
                },
            ]
        )

    metrics.append(
        {
            "metric_name": "http_requests_total",
            "service_name": "api-gateway",
            "timestamp": now.isoformat(),
            "value": req_rate,
            "metric_type": "counter",
            "unit": "req/s",
            "labels": {"env": "simulator"},
            "environment": "simulator",
            "is_simulated": True,
        }
    )
    metrics.append(
        {
            "metric_name": "database_connection_count",
            "service_name": "database-service",
            "timestamp": now.isoformat(),
            "value": db_conns,
            "metric_type": "gauge",
            "unit": "connections",
            "labels": {"pool": "primary"},
            "environment": "simulator",
            "is_simulated": True,
        }
    )

    # Distributed trace across the 4 logical services
    spans.extend(
        [
            {
                "trace_id": trace_id,
                "span_id": root_span_id,
                "parent_span_id": None,
                "service_name": "api-gateway",
                "operation_name": "POST /api/checkout",
                "start_time": now.isoformat(),
                "duration_ms": gateway_ms,
                "status": gateway_status,
                "attributes": base_attrs,
                "environment": "simulator",
                "is_simulated": True,
            },
            {
                "trace_id": trace_id,
                "span_id": user_span_id,
                "parent_span_id": root_span_id,
                "service_name": "user-service",
                "operation_name": "verify_session",
                "start_time": (now + timedelta(milliseconds=3)).isoformat(),
                "duration_ms": user_ms,
                "status": "OK",
                "attributes": base_attrs,
                "environment": "simulator",
                "is_simulated": True,
            },
            {
                "trace_id": trace_id,
                "span_id": pay_span_id,
                "parent_span_id": root_span_id,
                "service_name": "payment-service",
                "operation_name": "process_payment",
                "start_time": (now + timedelta(milliseconds=8)).isoformat(),
                "duration_ms": pay_ms,
                "status": pay_status,
                "attributes": base_attrs,
                "environment": "simulator",
                "is_simulated": True,
            },
            {
                "trace_id": trace_id,
                "span_id": db_span_id,
                "parent_span_id": user_span_id,
                "service_name": "database-service",
                "operation_name": "SELECT users",
                "start_time": (now + timedelta(milliseconds=10)).isoformat(),
                "duration_ms": db_ms,
                "status": db_status,
                "attributes": base_attrs,
                "environment": "simulator",
                "is_simulated": True,
            },
        ]
    )

    return logs, metrics, spans
