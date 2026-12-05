"""Document management: versioned uploads, journaled downloads, archiving."""

import uuid
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, or_, select

from app.core.context import TenantContext, require
from app.core.errors import Conflict, NotFound
from app.models.operations import Document, DocumentAccessLog, DocumentVersion
from app.schemas.common import Page
from app.schemas.operations import AccessLogOut, DocumentOut
from app.services import storage
from app.services.common import audit_ctx, get_owned, paginate

router = APIRouter(prefix="/documents", tags=["documents"])
DRead = Annotated[TenantContext, Depends(require("documents.read"))]
DWrite = Annotated[TenantContext, Depends(require("documents.write"))]
DocType = Literal["procedure", "instruction", "technical_sheet", "quality", "haccp", "report", "certificate", "other"]


def _store_version(ctx: TenantContext, doc: Document, file: UploadFile, change_notes: str | None) -> DocumentVersion:
    data = file.file.read()
    name, content_type, digest = storage.validate_upload(file.filename or "", data)
    key = storage.new_key(ctx.tenant_id, name)
    storage.get_storage().put(key, data, content_type)
    doc.current_version += 1
    v = DocumentVersion(
        tenant_id=ctx.tenant_id,
        document_id=doc.id,
        version=doc.current_version,
        storage_key=key,
        filename=name,
        content_type=content_type,
        size_bytes=len(data),
        sha256=digest,
        change_notes=change_notes,
        uploaded_by=ctx.user_id,
    )
    ctx.db.add(v)
    ctx.db.flush()
    ctx.db.refresh(doc)
    audit_ctx(ctx, "document.version_uploaded", "document", doc.id, version=v.version, sha256=digest)
    return v


@router.get("", response_model=Page[DocumentOut])
def list_documents(
    ctx: DRead,
    q: str | None = None,
    doc_type: str | None = None,
    include_archived: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(Document).where(Document.tenant_id == ctx.tenant_id, Document.deleted_at.is_(None))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Document.title).like(like), func.lower(Document.code).like(like)))
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if not include_archived:
        stmt = stmt.where(Document.status != "archived")
    return paginate(ctx.db, stmt.order_by(Document.code), page, page_size)


@router.post("", response_model=DocumentOut, status_code=201)
def create_document(
    ctx: DWrite,
    code: Annotated[str, Form(min_length=1, max_length=40)],
    title: Annotated[str, Form(min_length=2, max_length=255)],
    doc_type: Annotated[DocType, Form()],
    file: Annotated[UploadFile, File()],
    description: Annotated[str | None, Form()] = None,
) -> Document:
    exists = ctx.db.scalar(select(Document.id).where(Document.tenant_id == ctx.tenant_id, Document.code == code))
    if exists:
        raise Conflict(f"Le code document {code} existe déjà")
    doc = Document(
        tenant_id=ctx.tenant_id,
        code=code,
        title=title,
        doc_type=doc_type,
        description=description,
        status="active",
        current_version=0,
        owner_user_id=ctx.user_id,
    )
    ctx.db.add(doc)
    ctx.db.flush()
    _store_version(ctx, doc, file, "Version initiale")
    return doc


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: uuid.UUID, ctx: DRead) -> Document:
    doc = get_owned(ctx, Document, document_id, "Document")
    ctx.db.add(DocumentAccessLog(tenant_id=ctx.tenant_id, document_id=doc.id, user_id=ctx.user_id, action="view"))
    return doc


@router.post("/{document_id}/versions", response_model=DocumentOut, status_code=201)
def add_version(
    document_id: uuid.UUID,
    ctx: DWrite,
    file: Annotated[UploadFile, File()],
    change_notes: Annotated[str | None, Form()] = None,
) -> Document:
    doc = get_owned(ctx, Document, document_id, "Document")
    if doc.status == "archived":
        raise Conflict("Document archivé : aucune nouvelle version possible")
    _store_version(ctx, doc, file, change_notes)
    return doc


@router.get("/{document_id}/versions/{version}/download")
def download(document_id: uuid.UUID, version: int, ctx: DRead) -> Response:
    doc = get_owned(ctx, Document, document_id, "Document")
    v = ctx.db.scalars(
        select(DocumentVersion).where(DocumentVersion.document_id == doc.id, DocumentVersion.version == version)
    ).first()
    if v is None:
        raise NotFound("Version introuvable")
    data = storage.get_storage().get(v.storage_key)
    ctx.db.add(
        DocumentAccessLog(
            tenant_id=ctx.tenant_id, document_id=doc.id, version_id=v.id, user_id=ctx.user_id, action="download"
        )
    )
    return Response(
        content=data,
        media_type=v.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(v.filename)}",
            "X-Content-Type-Options": "nosniff",
            "X-Checksum-Sha256": v.sha256,
        },
    )


@router.get("/{document_id}/access-logs", response_model=list[AccessLogOut])
def access_logs(document_id: uuid.UUID, ctx: DWrite) -> list[DocumentAccessLog]:
    doc = get_owned(ctx, Document, document_id, "Document")
    return list(
        ctx.db.scalars(
            select(DocumentAccessLog)
            .where(DocumentAccessLog.document_id == doc.id)
            .order_by(DocumentAccessLog.accessed_at.desc())
            .limit(500)
        )
    )


@router.post("/{document_id}/archive", response_model=DocumentOut)
def archive(document_id: uuid.UUID, ctx: DWrite) -> Document:
    doc = get_owned(ctx, Document, document_id, "Document")
    doc.status = "archived"
    audit_ctx(ctx, "document.archived", "document", doc.id, code=doc.code)
    return doc
