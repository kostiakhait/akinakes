# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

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
        print(f"[agent_registry] Installing {pip_name}...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])

from contextlib import asynccontextmanager
from fastapi import FastAPI
import uvicorn

from log_setup import setup_logging
from storage import init_db
from api.agents import router as agents_router

logger = setup_logging("agent_registry")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("agent_registry started")
    yield


app = FastAPI(title="Akinakes Agent Registry", version="0.1.0", lifespan=lifespan)
app.include_router(agents_router)


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8005, reload=False)
