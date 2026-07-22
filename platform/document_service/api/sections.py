# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from models import (Section, CreateSectionRequest, PatchSectionRequest,
                    PatchSectionSynopsisRequest, LockSectionRequest, VALID_SECTION_TYPES)
from storage import (get_document, save_section, get_section,
                     update_section_content, create_version,
                     lock_section, unlock_section, list_child_sections,
                     list_sections, patch_section_synopsis, get_doc_id_for_section)
from api._bus import publish_event

router = APIRouter()


@router.get("/sections/{section_id}")
def get_section_by_id(section_id: str):
    """Resolve a section_id to its document_id (used by maintainer agent)."""
    doc_id = get_doc_id_for_section(section_id)
    if not doc_id:
        raise HTTPException(status_code=404, detail="Section not found")
    return {"section_id": section_id, "document_id": doc_id}


@router.get("/documents/{doc_id}/sections")
def get_sections(doc_id: str):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return [s.model_dump(mode="json") for s in list_sections(doc_id)]


@router.get("/documents/{doc_id}/sections/{section_id}")
def get_single_section(doc_id: str, section_id: str):
    section = get_section(doc_id, section_id)
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    return section.model_dump(mode="json")


@router.post("/documents/{doc_id}/sections", status_code=201)
def create_section(doc_id: str, req: CreateSectionRequest):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    if req.section_type not in VALID_SECTION_TYPES:
        raise HTTPException(status_code=422, detail=f"Invalid section_type '{req.section_type}'")
    section = Section(title=req.title, content=req.content,
                      content_type=req.content_type,
                      table_data=req.table_data, order=req.order,
                      section_type=req.section_type,
                      parent_section_id=req.parent_section_id)
    save_section(section, doc_id)
    publish_event({
        "type": "event.section_created",
        "doc_id": doc_id,
        "section_id": section.id,
        "title": section.title,
    })
    return JSONResponse(status_code=201, content=section.model_dump(mode="json"))


@router.patch("/documents/{doc_id}/sections/{section_id}")
def patch_section(doc_id: str, section_id: str, req: PatchSectionRequest):
    section = get_section(doc_id, section_id)
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    if section.locked_by and section.locked_by != req.agent_uid:
        raise HTTPException(status_code=409,
                            detail=f"Section is locked by '{section.locked_by}'")
    if req.content is not None:
        update_section_content(doc_id, section_id, req.content)
    if req.table_data is not None:
        section = get_section(doc_id, section_id)
        section.table_data = req.table_data
        save_section(section, doc_id)
    if req.language is not None:
        section = get_section(doc_id, section_id)
        section.language = req.language
        section.updated_at = datetime.utcnow()
        save_section(section, doc_id)
    create_version(doc_id, chain_id=req.chain_id)
    publish_event({
        "type": "event.section_written",
        "doc_id": doc_id,
        "section_id": section_id,
    }, chain_id=req.chain_id)
    return get_section(doc_id, section_id).model_dump(mode="json")


@router.post("/documents/{doc_id}/sections/{section_id}/lock")
def lock_sec(doc_id: str, section_id: str, req: LockSectionRequest):
    section = lock_section(doc_id, section_id, req.agent_uid)
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    return section.model_dump(mode="json")


@router.delete("/documents/{doc_id}/sections/{section_id}/lock", status_code=204)
def unlock_sec(doc_id: str, section_id: str):
    section = unlock_section(doc_id, section_id)
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")


@router.get("/documents/{doc_id}/sections/{section_id}/children")
def get_children(doc_id: str, section_id: str):
    if not get_section(doc_id, section_id):
        raise HTTPException(status_code=404, detail="Section not found")
    return [s.model_dump(mode="json") for s in list_child_sections(doc_id, section_id)]


@router.patch("/documents/{doc_id}/sections/{section_id}/synopsis")
def patch_synopsis(doc_id: str, section_id: str, req: PatchSectionSynopsisRequest):
    section = patch_section_synopsis(doc_id, section_id, req.synopsis, req.synopsis_hash)
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    publish_event({
        "type": "event.section_synopsis_updated",
        "doc_id": doc_id,
        "section_id": section_id,
        "synopsis_hash": req.synopsis_hash,
    })
    return section.model_dump(mode="json")
