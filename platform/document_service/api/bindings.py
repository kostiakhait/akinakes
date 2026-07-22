# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from models import BindDocumentRequest
from storage import get_document, add_binding, remove_binding, undo_binding, list_bindings

router = APIRouter()


@router.get("/projects/{project_id}/documents")
def get_bindings(project_id: str, include_removed: bool = False):
    bindings = list_bindings(project_id, include_removed=include_removed)
    return [b.model_dump(mode="json") for b in bindings]


@router.post("/projects/{project_id}/documents", status_code=201)
def bind_document(project_id: str, req: BindDocumentRequest):
    if not get_document(req.doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    binding = add_binding(project_id, req.doc_id,
                          is_external=req.is_external, chain_id=req.chain_id)
    return JSONResponse(status_code=201, content=binding.model_dump(mode="json"))


@router.delete("/projects/{project_id}/documents/{doc_id}", status_code=204)
def unbind_document(project_id: str, doc_id: str):
    if not remove_binding(project_id, doc_id):
        raise HTTPException(status_code=404, detail="Binding not found")


@router.post("/projects/{project_id}/documents/{doc_id}/undo", status_code=200)
def undo_unbind(project_id: str, doc_id: str):
    if not undo_binding(project_id, doc_id):
        raise HTTPException(status_code=404, detail="No removed binding to restore")
    return {"status": "restored"}
