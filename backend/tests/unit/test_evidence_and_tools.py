"""Unit tests for EvidenceCollector deduplication, redaction, and ID validation."""

from datetime import UTC, datetime

from app.investigation.evidence import EvidenceCollector, filter_valid_evidence_ids


def test_evidence_collector_dedup_redaction_and_bounds() -> None:
    collector = EvidenceCollector(max_items=2)
    now = datetime.now(UTC)

    e1 = collector.add(
        evidence_type="LOG",
        source_record_id="log-1",
        service_name="api-gateway",
        timestamp=now,
        attributes={"message": "Failed", "api_key": "sk-secret123456"},
        relevance_explanation="Error log",
        retrieval_method="search_logs_tool",
        relevance_score=0.9,
    )
    assert e1 is not None
    assert e1.attributes["api_key"] == "[REDACTED]"

    # Duplicate source_record_id returns existing item
    e1_dup = collector.add(
        evidence_type="LOG",
        source_record_id="log-1",
        service_name="api-gateway",
        timestamp=now,
        attributes={"message": "Failed"},
        relevance_explanation="Error log",
        retrieval_method="search_logs_tool",
    )
    assert e1_dup is not None
    assert e1_dup.id == e1.id

    e2 = collector.add(
        evidence_type="METRIC",
        source_record_id="met-1",
        service_name="api-gateway",
        timestamp=now,
        attributes={"value": 850.0},
        relevance_explanation="High latency",
        retrieval_method="analyze_metrics_tool",
        relevance_score=0.8,
    )
    assert e2 is not None

    # Exceeding max_items returns None
    e3 = collector.add(
        evidence_type="TRACE",
        source_record_id="tr-1",
        service_name="api-gateway",
        timestamp=now,
        attributes={},
        relevance_explanation="Extra",
        retrieval_method="analyze_traces_tool",
    )
    assert e3 is None

    filtered = filter_valid_evidence_ids(collector.valid_ids, [e1.id, "fabricated-id", e2.id])
    assert filtered == [e1.id, e2.id]
