# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel

from models.agent import AgentDescriptor
from models.message import Message


class PollRequest(BaseModel):
    agent: AgentDescriptor
    limit: int = 10
    waitSeconds: int = 0


class QueryRequest(BaseModel):
    receiverUid: str
    chainId: Optional[str] = None
    payloadType: Optional[str] = None
    producedBy: Optional[str] = None
    limit: int = 50


class PublishResponse(BaseModel):
    ok: bool
    messageId: str
    chainId: str
    expiresAt: str


class DeliveryItem(BaseModel):
    deliveryId: str
    matchScore: float
    message: Message


class PollResponse(BaseModel):
    ok: bool
    agentUid: str
    messages: List[DeliveryItem]
