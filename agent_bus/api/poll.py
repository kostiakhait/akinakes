# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

import asyncio
import time
from typing import List

from fastapi import APIRouter

import config
from logger import get_logger
from matching.rule_based import RuleBasedMatcher
from models.api import DeliveryItem, PollRequest, PollResponse
from models.message import Message
from storage.deliveries import get_agents_delivered_to, get_delivery_count, record_delivery
from storage.messages import delete_expired, get_active_messages
import logging

router = APIRouter()
log = get_logger("api.poll")
_matcher = RuleBasedMatcher()


def _collect_matches(agent, limit: int) -> List[DeliveryItem]:
    raw_messages = get_active_messages()
    candidates = []

    for row in raw_messages:
        try:
            msg = Message.model_validate_json(row["rawJson"])
        except Exception as exc:
            logger.error("unhandled exception: %s", exc, exc_info=True)
            log.exception(f"Failed to deserialise message {row['messageId']}")
            continue

        delivered_agents = get_agents_delivered_to(msg.envelope.messageId)
        delivery_count = get_delivery_count(msg.envelope.messageId)
        result = _matcher.match(msg, agent, delivered_agents, delivery_count)

        if result is None:
            log.debug(
                f"POLL_REJECT agentUid={agent.uid} messageId={msg.envelope.messageId} "
                f"reason=HARD_FILTER"
            )
        else:
            candidates.append((msg, result.match_score, row["createdAt"]))

    # Sort: match_score desc, createdAt asc
    candidates.sort(key=lambda x: (-x[1], x[2]))
    candidates = candidates[:limit]

    items = []
    for msg, score, _ in candidates:
        delivery_id = record_delivery(
            msg.envelope.messageId, agent.uid, agent.version, score
        )
        log.info(
            f"POLL agentUid={agent.uid} messageId={msg.envelope.messageId} score={score}"
        )
        items.append(DeliveryItem(deliveryId=delivery_id, matchScore=score, message=msg))

    return items


@router.post("/messages/poll", response_model=PollResponse)
async def poll(request: PollRequest) -> PollResponse:
    delete_expired()

    limit = min(request.limit, config.MAX_POLL_LIMIT)
    agent = request.agent

    items = _collect_matches(agent, limit)

    if not items and request.waitSeconds > 0:
        deadline = time.monotonic() + request.waitSeconds
        while time.monotonic() < deadline:
            await asyncio.sleep(config.LONG_POLL_TICK_SECONDS)
            delete_expired()
            items = _collect_matches(agent, limit)
            if items:
                break

    return PollResponse(ok=True, agentUid=agent.uid, messages=items)
