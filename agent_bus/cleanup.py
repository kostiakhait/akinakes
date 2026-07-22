# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

import asyncio

from fastapi import FastAPI

import config
from logger import get_logger
from storage.messages import delete_expired
import logging

log = get_logger("cleanup")


def start_cleanup_task(app: FastAPI) -> None:
    @app.on_event("startup")
    async def _cleanup_loop() -> None:
        async def _run() -> None:
            while True:
                await asyncio.sleep(config.CLEANUP_INTERVAL_SECONDS)
                try:
                    removed = delete_expired()
                    log.info(f"CLEANUP removed={removed} messages")
                except Exception as exc:
                    logger.error("unhandled exception: %s", exc, exc_info=True)
                    log.exception("Cleanup task failed")

        asyncio.create_task(_run())
