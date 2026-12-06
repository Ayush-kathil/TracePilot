"""Configurable failure scenario definitions for the synthetic microservices simulator."""

from dataclasses import dataclass

LOGICAL_SERVICES: tuple[str, ...] = (
    "api-gateway",
    "user-service",
    "payment-service",
    "database-service",
)


@dataclass(frozen=True)
class ScenarioDefinition:
    """Metadata and default parameters for a controllable failure scenario."""

    name: str
    title: str
    description: str
    default_duration_seconds: int
    severity: str
    affected_services: tuple[str, ...]


SCENARIOS: dict[str, ScenarioDefinition] = {
    "api_latency_spike": ScenarioDefinition(
        name="api_latency_spike",
        title="API Latency Spike",
        description="Simulates elevated API response times and slow downstream service calls.",
        default_duration_seconds=60,
        severity="high",
        affected_services=("api-gateway", "user-service"),
    ),
    "http_500_spike": ScenarioDefinition(
        name="http_500_spike",
        title="HTTP 500 Error Spike",
        description="Simulates elevated server 500 errors, failed requests, and error-rate spikes.",
        default_duration_seconds=60,
        severity="critical",
        affected_services=("api-gateway", "payment-service"),
    ),
    "memory_spike": ScenarioDefinition(
        name="memory_spike",
        title="Memory Consumption Spike",
        description="Simulates steadily increasing memory usage and degraded response times.",
        default_duration_seconds=90,
        severity="high",
        affected_services=("payment-service",),
    ),
    "db_connection_exhaustion": ScenarioDefinition(
        name="db_connection_exhaustion",
        title="Database Connection Exhaustion",
        description="Simulates connection pool saturation, acquisition failures, and timeouts.",
        default_duration_seconds=60,
        severity="critical",
        affected_services=("database-service", "user-service", "api-gateway"),
    ),
    "dependency_failure": ScenarioDefinition(
        name="dependency_failure",
        title="Service Dependency Failure",
        description="Simulates payment-service unavailability causing cascading gateway errors.",
        default_duration_seconds=60,
        severity="critical",
        affected_services=("payment-service", "api-gateway"),
    ),
    "traffic_surge": ScenarioDefinition(
        name="traffic_surge",
        title="Traffic Surge",
        description="Simulates a sudden surge in incoming requests, CPU usage, and concurrency.",
        default_duration_seconds=60,
        severity="medium",
        affected_services=("api-gateway", "user-service", "payment-service"),
    ),
}
