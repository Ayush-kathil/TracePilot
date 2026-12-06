"""Unit tests for RAG document validation, chunking, and local embeddings."""

import pytest

from app.investigation.retrieval.chunker import chunk_text
from app.investigation.retrieval.embeddings import LocalHashEmbeddingProvider, cosine_similarity
from app.investigation.retrieval.parser import DocumentValidationError, validate_and_extract_text


def test_document_validation_and_chunking() -> None:
    md_bytes = b"# Payment Runbook\n\nWhen payment-service returns 503, check connection pool."
    text, sha, ctype = validate_and_extract_text("payment_runbook.md", md_bytes)
    assert "503" in text
    assert len(sha) == 64
    assert ctype == "text/markdown"

    with pytest.raises(DocumentValidationError):
        validate_and_extract_text("exploit.exe", b"MZ...")

    with pytest.raises(DocumentValidationError):
        validate_and_extract_text("empty.txt", b"")

    long_text = " ".join(["connection pool exhausted timeout"] * 40)
    chunks = chunk_text(long_text, chunk_size=200, chunk_overlap=40)
    assert len(chunks) >= 3
    assert all(len(c) <= 200 for c in chunks)


@pytest.mark.asyncio
async def test_local_embeddings_similarity() -> None:
    provider = LocalHashEmbeddingProvider(dim=128)
    vecs = await provider.embed(
        [
            "database connection pool exhausted timeout",
            "database connection pool timeout errors",
            "frontend css color theme",
        ]
    )
    sim_related = cosine_similarity(vecs[0], vecs[1])
    sim_unrelated = cosine_similarity(vecs[0], vecs[2])
    assert sim_related > sim_unrelated
    assert sim_related > 0.5
