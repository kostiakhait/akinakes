# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter

import config
from storage.deliveries import get_recent_deliveries
from storage.messages import get_active_messages

router = APIRouter()


@router.get("/debug/messages/active")
async def active_messages() -> List[Dict[str, Any]]:
    rows = get_active_messages()
    return [
        {
            "messageId": r["messageId"],
            "chainId": r["chainId"],
            "payloadType": r["payloadType"],
            "createdAt": r["createdAt"],
            "expiresAt": r["expiresAt"],
            "routeFirst": r["routeFirst"],
            "returnTo": r["returnTo"],
        }
        for r in rows
    ]


@router.get("/debug/deliveries")
async def deliveries() -> List[Dict[str, Any]]:
    return get_recent_deliveries(config.DEBUG_DELIVERIES_LIMIT)
