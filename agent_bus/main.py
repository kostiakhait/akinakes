# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

##############################################################################
#### Agent Bus — Akinakes message bus server                              ####
#### Self-contained: dependencies installed automatically on first run.   ####
##############################################################################

import subprocess
import sys

REQUIRED = [
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn[standard]"),
    ("pydantic", "pydantic"),
]

for import_name, pip_name in REQUIRED:
    try:
        __import__(import_name)
    except ImportError:
        print(f"[agent_bus] Installing {pip_name}...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])

# ---------------------------------------------------------------------------

import uvicorn
from fastapi import FastAPI

import logger as _logger_module
from api.debug import router as debug_router
from api.metrics import router as metrics_router
from api.poll import router as poll_router
from api.publish import router as publish_router
from api.query import router as query_router
from cleanup import start_cleanup_task
from storage.db import init_db

log = _logger_module.get_logger("main")


def create_app() -> FastAPI:
    app = FastAPI(title="Agent Bus — Akinakes", version="1.0.0")
    app.include_router(publish_router)
    app.include_router(poll_router)
    app.include_router(query_router)
    app.include_router(debug_router)
    app.include_router(metrics_router)
    start_cleanup_task(app)
    return app


if __name__ == "__main__":
    init_db()
    log.info("Agent Bus starting on http://0.0.0.0:8000")
    app = create_app()
    uvicorn.run(app, host="0.0.0.0", port=8000)
