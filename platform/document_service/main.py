# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import subprocess
import sys

REQUIRED = [
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn[standard]"),
    ("pydantic", "pydantic"),
    ("httpx", "httpx"),
]
for import_name, pip_name in REQUIRED:
    try:
        __import__(import_name)
    except ImportError:
        print(f"[document_service] Installing {pip_name}...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])

import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
import uvicorn

from log_setup import setup_logging
from storage import init_db

_VERSION = os.getenv("AKINAKES_VERSION", "dev")
from api.documents import router as docs_router
from api.sections import router as sections_router
from api.versions import router as versions_router
from api.edits import router as edits_router
from api.tags import router as tags_router
from api.search import router as search_router
from api.bindings import router as bindings_router
from api.import_export import router as import_export_router
from api.files import router as files_router

logger = setup_logging("document_svc")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("document_svc started")
    yield


app = FastAPI(
    title="Akinakes Document Service",
    version=_VERSION,
    description=(
        "Stores and manages documents, sections, versions, edits, tags, and file attachments. "
        "Publishes bus events on every mutation (Phase 31). "
        "All documents must belong to a room via `project_id` (Phase 34)."
    ),
    contact={"name": "Akinakes Platform", "email": "admin@akinakes.local"},
    lifespan=lifespan,
)

# search before documents to avoid /documents/search matching /documents/{doc_id}
app.include_router(search_router)
app.include_router(docs_router)
app.include_router(sections_router)
app.include_router(versions_router)
app.include_router(edits_router)
app.include_router(tags_router)
app.include_router(bindings_router)
app.include_router(import_export_router)
app.include_router(files_router)


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=False)
