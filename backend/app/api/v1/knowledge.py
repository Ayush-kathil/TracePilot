"""Knowledge base document upload, re-indexing, and semantic search endpoints."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.investigation.models import KnowledgeDocument
from app.investigation.retrieval.parser import MAX_DOCUMENT_BYTES, DocumentValidationError
from app.investigation.retrieval.service import (
    ingest_knowledge_document,
    reindex_knowledge_document,
    search_knowledge_base,
)
from app.investigation.schemas import (
    KnowledgeDocumentResponse,
    KnowledgeSearchHit,
    KnowledgeSearchRequest,
)
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def _to_doc_response(doc: KnowledgeDocument) -> KnowledgeDocumentResponse:
    return KnowledgeDocumentResponse(
        id=doc.id,
        title=doc.title,
        filename=doc.filename,
        content_type=doc.content_type,
        service_name=doc.service_name,
        sha256=doc.sha256,
        size_bytes=doc.size_bytes,
        chunk_count=doc.chunk_count,
        status=doc.status,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.post(
    "/documents",
    response_model=KnowledgeDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    service_name: str = Form(default="*"),
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocumentResponse:
    """Upload, validate, chunk, and index a technical document (.md, .txt, .pdf)."""
    raw_bytes = await file.read(MAX_DOCUMENT_BYTES + 1)
    try:
        doc, created = await ingest_knowledge_document(
            db,
            filename=file.filename or "untitled.txt",
            raw_bytes=raw_bytes,
            title=title,
            service_name=service_name,
            actor=current_user,
        )
    except DocumentValidationError as exc:
        code = (
            status.HTTP_413_CONTENT_TOO_LARGE
            if "exceeds limit" in str(exc)
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=code, detail=str(exc)) from exc

    if created:
        db.add(
            AuditLog(
                actor_id=current_user.id,
                action="knowledge.document_uploaded",
                resource_type="knowledge_document",
                resource_id=doc.id,
                details={"filename": doc.filename, "chunks": doc.chunk_count},
            )
        )
    return _to_doc_response(doc)


@router.get("/documents", response_model=PaginatedResponse[KnowledgeDocumentResponse])
async def list_documents(
    service_name: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[KnowledgeDocumentResponse]:
    """List indexed knowledge base documents with pagination."""
    stmt = select(KnowledgeDocument)
    count_stmt = select(func.count()).select_from(KnowledgeDocument)
    if service_name:
        stmt = stmt.where(KnowledgeDocument.service_name == service_name)
        count_stmt = count_stmt.where(KnowledgeDocument.service_name == service_name)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = (
        await db.execute(
            stmt.order_by(KnowledgeDocument.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()
    return PaginatedResponse[KnowledgeDocumentResponse](
        items=[_to_doc_response(d) for d in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/documents/{document_id}", response_model=KnowledgeDocumentResponse)
async def get_document(
    document_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocumentResponse:
    """Retrieve metadata for a single knowledge document."""
    doc = (
        await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == document_id))
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )
    return _to_doc_response(doc)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: str,
    current_user: User = Depends(require_roles("admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a knowledge document and its chunks."""
    doc = (
        await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == document_id))
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )
    await db.delete(doc)
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="knowledge.document_deleted",
            resource_type="knowledge_document",
            resource_id=document_id,
        )
    )


@router.post("/documents/{document_id}/reindex", response_model=KnowledgeDocumentResponse)
async def reindex_document(
    document_id: str,
    current_user: User = Depends(require_roles("admin", "sre", "engineer")),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocumentResponse:
    """Re-chunk and re-embed an existing knowledge document."""
    doc = (
        await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == document_id))
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )
    await reindex_knowledge_document(db, doc)
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="knowledge.document_reindexed",
            resource_type="knowledge_document",
            resource_id=doc.id,
        )
    )
    return _to_doc_response(doc)


@router.post("/search", response_model=list[KnowledgeSearchHit])
async def search_documents(
    payload: KnowledgeSearchRequest,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeSearchHit]:
    """Search indexed documentation chunks with source attribution."""
    return await search_knowledge_base(
        db,
        query=payload.query,
        service_name=payload.service_name,
        top_k=payload.top_k,
        min_score=payload.min_score,
    )
