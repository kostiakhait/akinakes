# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from models import AddTagRequest
from storage import get_document, add_tag, remove_tag, list_tags

router = APIRouter()


@router.get("/documents/{doc_id}/tags")
def get_tags(doc_id: str):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return list_tags(doc_id)


@router.post("/documents/{doc_id}/tags", status_code=201)
def post_tag(doc_id: str, req: AddTagRequest):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    add_tag(doc_id, req.tag)
    return JSONResponse(status_code=201, content={"tag": req.tag})


@router.delete("/documents/{doc_id}/tags/{tag}", status_code=204)
def delete_tag(doc_id: str, tag: str):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    remove_tag(doc_id, tag)
