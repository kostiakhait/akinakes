# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter

from logger import get_logger
from models.api import PublishResponse
from models.message import Message
from storage.messages import save_message

router = APIRouter()
log = get_logger("api.publish")


@router.post("/messages/publish", response_model=PublishResponse)
async def publish(message: Message) -> PublishResponse:
    env = message.envelope

    if not env.lifecycle.expiresAt:
        env.lifecycle.expiresAt = (
            env.lifecycle.createdAt + timedelta(seconds=env.lifecycle.ttlSeconds)
        )

    save_message(message)

    ttl = env.lifecycle.ttlSeconds
    log.info(
        f"PUBLISH messageId={env.messageId} chainId={env.chainId} "
        f"type={message.payload.type} ttl={ttl}"
    )

    return PublishResponse(
        ok=True,
        messageId=env.messageId,
        chainId=env.chainId,
        expiresAt=env.lifecycle.expiresAt.isoformat(),
    )
