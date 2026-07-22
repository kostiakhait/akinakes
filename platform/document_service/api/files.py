# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Binary file storage for documents — used by OnlyOffice via WOPI-like callback."""
import httpx
import io
import json
import os
import zipfile
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.responses import FileResponse, JSONResponse, Response

from storage import get_document, update_document_meta
import logging
logger = logging.getLogger(__name__)

router = APIRouter()

FILES_DIR = Path(os.getenv("FILES_DIR", "/data/files"))


# ── Minimal empty-document generators (stdlib only) ───────────────────────────

def _make_empty_docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml"'
            ' ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>"
        ))
        zf.writestr("_rels/.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1"'
            ' Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"'
            ' Target="word/document.xml"/>'
            "</Relationships>"
        ))
        zf.writestr("word/document.xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p/><w:sectPr/></w:body></w:document>"
        ))
        zf.writestr("word/_rels/document.xml.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>'
        ))
    return buf.getvalue()


def _make_empty_xlsx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml"'
            ' ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml"'
            ' ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>"
        ))
        zf.writestr("_rels/.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1"'
            ' Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"'
            ' Target="xl/workbook.xml"/>'
            "</Relationships>"
        ))
        zf.writestr("xl/workbook.xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
            ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets>'
            "</workbook>"
        ))
        zf.writestr("xl/_rels/workbook.xml.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1"'
            ' Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"'
            ' Target="worksheets/sheet1.xml"/>'
            "</Relationships>"
        ))
        zf.writestr("xl/worksheets/sheet1.xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<sheetData/></worksheet>"
        ))
    return buf.getvalue()


def _ensure_files_dir() -> None:
    FILES_DIR.mkdir(parents=True, exist_ok=True)

_EXT = {
    "docx": "docx", "xlsx": "xlsx", "pdf": "pdf",
    "html": "html", "json": "json", "text": "txt", "markdown": "md",
}


def _file_path(doc_id: str, fmt: str) -> Path:
    ext = _EXT.get(fmt, fmt)
    return FILES_DIR / f"{doc_id}.{ext}"


# ── Upload ─────────────────────────────────────────────────────────

@router.post("/documents/{doc_id}/file", status_code=201)
async def upload_file(doc_id: str, file: UploadFile = File(...)):
    doc = get_document(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    _ensure_files_dir()
    content = await file.read()
    path = _file_path(doc_id, doc.format)
    path.write_bytes(content)
    return JSONResponse(status_code=201, content={"stored": str(path.name), "size": len(content)})


# ── Download ───────────────────────────────────────────────────────

@router.get("/documents/{doc_id}/file")
async def download_file(doc_id: str):
    doc = get_document(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    _ensure_files_dir()
    path = _file_path(doc_id, doc.format)
    media = {
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "pdf":  "application/pdf",
    }.get(doc.format, "application/octet-stream")
    fname = f"{doc.title}.{_EXT.get(doc.format, doc.format)}"

    if not path.exists():
        if doc.format == "docx":
            return Response(content=_make_empty_docx(), media_type=media,
                            headers={"Content-Disposition": f'attachment; filename="{fname}"'})
        if doc.format == "xlsx":
            return Response(content=_make_empty_xlsx(), media_type=media,
                            headers={"Content-Disposition": f'attachment; filename="{fname}"'})
        raise HTTPException(404, "No file stored for this document")

    return FileResponse(path=str(path), media_type=media, filename=fname)


# ── OnlyOffice callback ────────────────────────────────────────────
# OnlyOffice posts a JSON body with status and a download URL when the
# user saves. Status 2 = ready to save; status 6 = force-saved.

@router.post("/documents/{doc_id}/onlyoffice/callback")
async def onlyoffice_callback(doc_id: str, request: Request):
    doc = get_document(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    try:
        body = await request.json()
    except Exception as exc:
        logger.error("unhandled exception: %s", exc, exc_info=True)
        return JSONResponse({"error": 1})

    status = body.get("status")

    # status 2 = document ready to be saved
    # status 6 = document force-saved
    if status in (2, 6):
        url = body.get("url")
        if not url:
            return JSONResponse({"error": 1})
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                resp = await c.get(url)
            resp.raise_for_status()
            path = _file_path(doc_id, doc.format)
            path.write_bytes(resp.content)
        except Exception as e:
            return JSONResponse({"error": 1, "message": str(e)})

    # status 4 = document closed without changes — nothing to do
    return JSONResponse({"error": 0})
