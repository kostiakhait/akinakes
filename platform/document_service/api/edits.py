# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from models import Edit, CreateEditRequest
from typing import Optional
from storage import get_document, get_section, save_edit, get_edit, accept_edit, reject_edit, list_edits

router = APIRouter()


@router.get("/documents/{doc_id}/edits")
def get_edits(doc_id: str, status: Optional[str] = None):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return [e.model_dump(mode="json") for e in list_edits(doc_id, status=status)]


@router.post("/documents/{doc_id}/edits", status_code=201)
def create_edit(doc_id: str, req: CreateEditRequest):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    if not get_section(doc_id, req.section_id):
        raise HTTPException(status_code=404, detail="Section not found")
    edit = Edit(
        document_id=doc_id,
        section_id=req.section_id,
        content=req.content,
        type=req.type,
        author_uid=req.author_uid,
        chain_id=req.chain_id,
    )
    save_edit(edit)
    return JSONResponse(status_code=201, content=edit.model_dump(mode="json"))


@router.post("/documents/{doc_id}/edits/{edit_id}/accept")
def accept_edit_endpoint(doc_id: str, edit_id: str):
    result = accept_edit(edit_id)
    if not result:
        raise HTTPException(status_code=404, detail="Edit not found")
    edit, section, version = result
    return {
        "edit": edit.model_dump(mode="json"),
        "section": section.model_dump(mode="json") if section else None,
        "version": version.model_dump(mode="json"),
    }


@router.post("/documents/{doc_id}/edits/{edit_id}/reject")
def reject_edit_endpoint(doc_id: str, edit_id: str):
    edit = reject_edit(edit_id)
    if not edit:
        raise HTTPException(status_code=404, detail="Edit not found")
    return edit.model_dump(mode="json")
