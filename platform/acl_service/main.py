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
        print(f"[acl_service] Installing {pip_name}...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])

from contextlib import asynccontextmanager
from fastapi import FastAPI
import uvicorn

from log_setup import setup_logging
from storage import init_db
from api.rules    import router as rules_router
from api.check    import router as check_router
from api.profiles import router as profiles_router

logger = setup_logging("acl_svc")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("acl_svc started")
    yield


app = FastAPI(title="Akinakes ACL Service", version="0.1.0", lifespan=lifespan)
app.include_router(rules_router)
app.include_router(check_router)
app.include_router(profiles_router)


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8006, reload=False)
