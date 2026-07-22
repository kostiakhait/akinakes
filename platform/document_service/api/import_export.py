# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Import and export endpoints — publish tasks to Agent Bus, return job IDs."""
import uuid
from typing import Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Query
from fastapi.responses import JSONResponse

from models import VALID_FORMATS
from storage import get_document
from api._bus import publish_event
import logging
logger = logging.getLogger(__name__)

router = APIRouter()


def _publish_to_bus(payload: dict, chain_id: Optional[str] = None) -> bool:
    return publish_event(payload, chain_id=chain_id)


@router.post("/documents/import")
async def import_document(
    file: UploadFile = File(...),
    format: str = Query(...),
    title: Optional[str] = Query(None),
    project_id: Optional[str] = Query(None),
    chain_id: Optional[str] = Query(None),
):
    if format not in VALID_FORMATS:
        raise HTTPException(status_code=422, detail=f"Invalid format '{format}'")

    content = await file.read()
    job_id = str(uuid.uuid4())
    doc_title = title or file.filename or "Untitled"

    published = _publish_to_bus({
        "type": "task.format_import",
        "job_id": job_id,
        "format": format,
        "title": doc_title,
        "project_id": project_id,
        "content_b64": __import__("base64").b64encode(content).decode(),
    }, chain_id=chain_id)

    if not published:
        raise HTTPException(status_code=503,
                            detail="Agent Bus unavailable — import job not dispatched")

    return JSONResponse(status_code=202, content={"job_id": job_id, "status": "pending"})


@router.get("/documents/{doc_id}/export")
def export_document(doc_id: str, format: str = Query(...),
                    chain_id: Optional[str] = Query(None)):
    if format not in VALID_FORMATS:
        raise HTTPException(status_code=422, detail=f"Invalid format '{format}'")
    doc = get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    job_id = str(uuid.uuid4())

    published = _publish_to_bus({
        "type": "task.format_export",
        "job_id": job_id,
        "doc_id": doc_id,
        "format": format,
    }, chain_id=chain_id)

    if not published:
        raise HTTPException(status_code=503,
                            detail="Agent Bus unavailable — export job not dispatched")

    return JSONResponse(status_code=202, content={"job_id": job_id, "status": "pending"})
