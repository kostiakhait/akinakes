# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter

from logger import get_logger
from models.api import QueryRequest
from models.message import Message
from storage.messages import get_messages_by_chain
import logging

router = APIRouter()
log = get_logger("api.query")


@router.post("/messages/query")
async def query(request: QueryRequest) -> Dict[str, Any]:
    rows = get_messages_by_chain(
        chain_id=request.chainId or "",
        payload_type=request.payloadType,
        produced_by=request.producedBy,
        return_to=request.receiverUid if not request.chainId else None,
        limit=request.limit,
    )

    messages = []
    for row in rows:
        try:
            msg = Message.model_validate_json(row["rawJson"])
            messages.append(msg.model_dump())
        except Exception as exc:
            logger.error("unhandled exception: %s", exc, exc_info=True)
            log.exception(f"Failed to deserialise message {row.get('messageId')}")

    return {"ok": True, "messages": messages}
