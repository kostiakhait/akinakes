# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""GET /metrics — basic observability endpoint for Agent Bus."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter

from storage.db import get_connection

router = APIRouter()

_STARTED_AT = datetime.now(timezone.utc).isoformat()


@router.get("/metrics")
async def metrics() -> Dict[str, Any]:
    conn = get_connection()
    try:
        now = datetime.now(timezone.utc).isoformat()
        total_messages = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        active_messages = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE expiresAt > ?", (now,)
        ).fetchone()[0]
        total_deliveries = conn.execute("SELECT COUNT(*) FROM deliveries").fetchone()[0]
    finally:
        conn.close()

    return {
        "version":     "1.0.0",
        "uptime_since": _STARTED_AT,
        "messages":    {"total": total_messages, "active": active_messages},
        "deliveries":  {"total": total_deliveries},
    }
