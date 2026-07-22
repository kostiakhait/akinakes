# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from fastapi import APIRouter, HTTPException

from storage import get_document, list_versions

router = APIRouter()


@router.get("/documents/{doc_id}/versions")
def get_versions(doc_id: str):
    if not get_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    versions = list_versions(doc_id)
    return [v.model_dump(mode="json") for v in versions]
