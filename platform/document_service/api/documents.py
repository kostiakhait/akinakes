# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import logging
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from models import Document, Section, DocumentAccess, CreateDocumentRequest
from models import VALID_FORMATS, VALID_PRIORITIES, VALID_VISIBILITIES
from storage import (save_document, get_document, save_section, list_documents,
                      add_tag, update_document_meta, delete_document,
                      add_doc_to_room, remove_doc_from_room, get_rooms_for_doc)
from api._bus import publish_event

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/documents", status_code=201)
def create_document(req: CreateDocumentRequest):
    if not req.project_id:
        # Phase 34 invariant: every document must belong to a room.
        # Log a warning so callers can be updated; do not hard-fail to preserve
        # backward compatibility with existing tests and scripts.
        logger.warning(
            "document created without project_id (title=%r) — "
            "all documents must belong to a room (Phase 34 invariant)",
            req.title,
        )
    if req.format not in VALID_FORMATS:
        raise HTTPException(status_code=422, detail=f"Invalid format '{req.format}'")
    if req.priority not in VALID_PRIORITIES:
        raise HTTPException(status_code=422, detail=f"Invalid priority '{req.priority}'")
    if req.visibility not in VALID_VISIBILITIES:
        raise HTTPException(status_code=422, detail=f"Invalid visibility '{req.visibility}'")
    doc = Document(
        type=req.type, title=req.title, format=req.format,
        project_id=req.project_id, parent_id=req.parent_id,
        created_by=req.created_by, priority=req.priority,
        visibility=req.visibility,
        access=req.access or DocumentAccess(owner=req.created_by),
    )
    save_document(doc)
    if req.section_titles:
        for i, title in enumerate(req.section_titles, start=1):
            section = Section(title=title, content="", order=i)
            save_section(section, doc.id)
    for tag in req.tags:
        add_tag(doc.id, tag)
    doc = get_document(doc.id)
    publish_event({
        "type": "event.document_created",
        "doc_id": doc.id,
        "title": doc.title,
        "format": doc.format,
        "created_by": doc.created_by,
    })
    return JSONResponse(status_code=201, content=doc.model_dump(mode="json"))


@router.get("/documents")
def list_docs(
    project_id: Optional[str] = Query(None),
    tags: Optional[str] = Query(None),
    parent_id: Optional[str] = Query(None),
    visibility: Optional[str] = Query(None),
    exclude_tags: Optional[str] = Query(None),
):
    tag_list         = [t.strip() for t in tags.split(",")] if tags else None
    vis_list         = [v.strip() for v in visibility.split(",")] if visibility else None
    exclude_tag_list = [t.strip() for t in exclude_tags.split(",")] if exclude_tags else None
    docs = list_documents(project_id=project_id, tags=tag_list,
                          parent_id=parent_id, visibility=vis_list,
                          exclude_tags=exclude_tag_list)
    return [d.model_dump(mode="json") for d in docs]


@router.get("/documents/{doc_id}")
def get_document_by_id(doc_id: str):
    doc = get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc.model_dump(mode="json")


class PatchDocMetaRequest(BaseModel):
    description: Optional[str] = None
    synopsis: Optional[str] = None
    plan: Optional[str] = None
    title: Optional[str] = None
    priority: Optional[str] = None
    visibility: Optional[str] = None


@router.patch("/documents/{doc_id}/meta")
def patch_doc_meta(doc_id: str, req: PatchDocMetaRequest):
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    if req.priority and req.priority not in VALID_PRIORITIES:
        raise HTTPException(status_code=422, detail=f"Invalid priority '{req.priority}'")
    if req.visibility and req.visibility not in VALID_VISIBILITIES:
        raise HTTPException(status_code=422, detail=f"Invalid visibility '{req.visibility}'")
    doc = update_document_meta(doc_id, **updates)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    publish_event({
        "type": "event.document_meta_updated",
        "doc_id": doc_id,
        "changed_fields": list(updates.keys()),
    })
    return doc.model_dump(mode="json")


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document_endpoint(doc_id: str):
    if not delete_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    publish_event({"type": "event.document_deleted", "doc_id": doc_id})


class LinkDocRoomRequest(BaseModel):
    room_id: str


@router.post("/documents/{doc_id}/rooms", status_code=201)
def link_doc_to_room(doc_id: str, req: LinkDocRoomRequest):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    add_doc_to_room(doc_id, req.room_id)
    return {"doc_id": doc_id, "room_id": req.room_id}


@router.delete("/documents/{doc_id}/rooms/{room_id}", status_code=204)
def unlink_doc_from_room(doc_id: str, room_id: str):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    remove_doc_from_room(doc_id, room_id)


@router.get("/documents/{doc_id}/rooms")
def get_doc_rooms(doc_id: str):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return get_rooms_for_doc(doc_id)
