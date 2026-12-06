"""RAG document ingestion, chunking, re-indexing, and semantic search service."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.investigation.models import KnowledgeChunk, KnowledgeDocument
from app.investigation.retrieval.chunker import chunk_text
from app.investigation.retrieval.embeddings import (
    EmbeddingProvider,
    LocalHashEmbeddingProvider,
    cosine_similarity,
)
from app.investigation.retrieval.parser import validate_and_extract_text
from app.investigation.schemas import KnowledgeSearchHit
from app.models.user import User


def get_embedding_provider() -> EmbeddingProvider:
    """Return configured embedding provider (deterministic local hash by default)."""
    return LocalHashEmbeddingProvider(dim=128)


async def ingest_knowledge_document(
    db: AsyncSession,
    *,
    filename: str,
    raw_bytes: bytes,
    title: str | None = None,
    service_name: str = "*",
    actor: User | None = None,
    chunk_size: int = 600,
    chunk_overlap: int = 100,
) -> tuple[KnowledgeDocument, bool]:
    """Validate, deduplicate, chunk, embed, and persist a knowledge document."""
    text, sha256, content_type = validate_and_extract_text(filename, raw_bytes)

    existing = (
        await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.sha256 == sha256))
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    chunks = chunk_text(text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    provider = get_embedding_provider()
    embeddings = await provider.embed(chunks)

    doc = KnowledgeDocument(
        title=(title or filename).strip()[:240],
        filename=filename[:255],
        content_type=content_type,
        service_name=service_name.strip() or "*",
        sha256=sha256,
        size_bytes=len(raw_bytes),
        chunk_count=len(chunks),
        status="INDEXED",
        raw_text=text,
        uploaded_by_id=actor.id if actor else None,
    )
    db.add(doc)
    await db.flush()

    for idx, (chunk_str, emb) in enumerate(zip(chunks, embeddings, strict=True)):
        db.add(
            KnowledgeChunk(
                document_id=doc.id,
                chunk_index=idx,
                content=chunk_str,
                token_estimate=max(1, len(chunk_str.split())),
                embedding=emb,
                chunk_metadata={"service_name": doc.service_name, "filename": doc.filename},
            )
        )
    await db.flush()
    return doc, True


async def reindex_knowledge_document(
    db: AsyncSession,
    doc: KnowledgeDocument,
    *,
    chunk_size: int = 600,
    chunk_overlap: int = 100,
) -> KnowledgeDocument:
    """Rebuild chunks and embeddings for an existing KnowledgeDocument."""
    await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id))
    chunks = chunk_text(doc.raw_text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    provider = get_embedding_provider()
    embeddings = await provider.embed(chunks)

    for idx, (chunk_str, emb) in enumerate(zip(chunks, embeddings, strict=True)):
        db.add(
            KnowledgeChunk(
                document_id=doc.id,
                chunk_index=idx,
                content=chunk_str,
                token_estimate=max(1, len(chunk_str.split())),
                embedding=emb,
                chunk_metadata={"service_name": doc.service_name, "filename": doc.filename},
            )
        )
    doc.chunk_count = len(chunks)
    doc.status = "INDEXED"
    await db.flush()
    return doc


async def search_knowledge_base(
    db: AsyncSession,
    *,
    query: str,
    service_name: str | None = None,
    top_k: int = 5,
    min_score: float = 0.1,
) -> list[KnowledgeSearchHit]:
    """Perform metadata-filtered semantic similarity search over indexed chunks."""
    provider = get_embedding_provider()
    query_vec = (await provider.embed([query]))[0]

    stmt = (
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .where(KnowledgeDocument.status == "INDEXED")
    )
    if service_name:
        stmt = stmt.where(KnowledgeDocument.service_name.in_((service_name, "*")))

    rows = (await db.execute(stmt.limit(1000))).all()
    scored: list[KnowledgeSearchHit] = []
    for chunk, doc in rows:
        score = cosine_similarity(query_vec, chunk.embedding)
        if score >= min_score:
            scored.append(
                KnowledgeSearchHit(
                    chunk_id=chunk.id,
                    document_id=doc.id,
                    document_title=doc.title,
                    filename=doc.filename,
                    service_name=doc.service_name,
                    chunk_index=chunk.chunk_index,
                    score=round(score, 4),
                    content=chunk.content,
                )
            )

    scored.sort(key=lambda h: h.score, reverse=True)
    return scored[:top_k]
