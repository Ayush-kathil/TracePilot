"""Evidence collection, deduplication, redaction, and reference validation."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.investigation.models import InvestigationEvidence
from app.telemetry.normalizer import normalize_utc
from app.telemetry.redaction import redact_mapping


@dataclass
class CollectedEvidence:
    """In-memory verified evidence candidate prior to persistence."""

    id: str
    evidence_type: str
    source_record_id: str
    service_name: str
    timestamp: datetime
    attributes: dict[str, Any]
    relevance_explanation: str
    retrieval_method: str
    relevance_score: float


class EvidenceCollector:
    """Bounded, deduplicating evidence collector backed by real stored records."""

    def __init__(self, max_items: int = 60) -> None:
        self.max_items = max_items
        self._items: dict[tuple[str, str], CollectedEvidence] = {}

    def add(
        self,
        *,
        evidence_type: str,
        source_record_id: str,
        service_name: str,
        timestamp: datetime | None,
        attributes: dict[str, Any],
        relevance_explanation: str,
        retrieval_method: str,
        relevance_score: float = 0.5,
    ) -> CollectedEvidence | None:
        """Add an evidence item if under cap and not already collected."""
        key = (evidence_type, source_record_id)
        if key in self._items:
            return self._items[key]
        if len(self._items) >= self.max_items:
            return None

        cleaned_attrs, _ = redact_mapping(attributes)
        item = CollectedEvidence(
            id=str(uuid.uuid4()),
            evidence_type=evidence_type,
            source_record_id=source_record_id,
            service_name=service_name,
            timestamp=normalize_utc(timestamp),
            attributes=cleaned_attrs,
            relevance_explanation=relevance_explanation[:500],
            retrieval_method=retrieval_method,
            relevance_score=round(max(0.0, min(1.0, relevance_score)), 3),
        )
        self._items[key] = item
        return item

    @property
    def items(self) -> list[CollectedEvidence]:
        """Return collected evidence sorted by descending relevance."""
        return sorted(self._items.values(), key=lambda e: e.relevance_score, reverse=True)

    @property
    def valid_ids(self) -> set[str]:
        """Return the set of all verified evidence IDs."""
        return {item.id for item in self._items.values()}

    async def persist(self, db: AsyncSession, investigation_id: str) -> list[InvestigationEvidence]:
        """Persist collected evidence rows for an investigation."""
        rows: list[InvestigationEvidence] = []
        for item in self.items:
            row = InvestigationEvidence(
                id=item.id,
                investigation_id=investigation_id,
                evidence_type=item.evidence_type,
                source_record_id=item.source_record_id,
                service_name=item.service_name,
                timestamp=item.timestamp,
                attributes=item.attributes,
                relevance_explanation=item.relevance_explanation,
                retrieval_method=item.retrieval_method,
                relevance_score=item.relevance_score,
            )
            db.add(row)
            rows.append(row)
        await db.flush()
        return rows


def filter_valid_evidence_ids(known_ids: set[str], candidate_ids: list[str]) -> list[str]:
    """Strip any fabricated or unknown evidence IDs while preserving order."""
    seen: set[str] = set()
    valid: list[str] = []
    for eid in candidate_ids:
        if eid in known_ids and eid not in seen:
            seen.add(eid)
            valid.append(eid)
    return valid
