# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class Scope(BaseModel):
    roles: List[str] = []
    domains: List[str] = []
    specialization: List[str] = []
    stage: List[str] = []


class Routing(BaseModel):
    targetAgentUids: List[str] = []
    targetGroups: List[str] = []
    targetPipelines: List[str] = []
    route: List[str] = []
    returnTo: Optional[str] = None
    maxDeliveries: Optional[int] = None
    clientTag: Optional[str] = None


class Lifecycle(BaseModel):
    ttlSeconds: int
    createdAt: datetime
    expiresAt: Optional[datetime] = None


class TraceEntry(BaseModel):
    uid: str
    version: str
    matchScore: Optional[float] = None
    selfScore: Optional[float] = None


class Trace(BaseModel):
    producedBy: str
    path: List[TraceEntry] = []


class Scores(BaseModel):
    matchScore: Optional[float] = None
    selfScore: Optional[float] = None


class Envelope(BaseModel):
    messageId: str = Field(default_factory=lambda: str(uuid4()))
    chainId: str
    parentId: Optional[str] = None
    senderUid: str
    scope: Scope = Field(default_factory=Scope)
    routing: Routing = Field(default_factory=Routing)
    lifecycle: Lifecycle
    trace: Trace
    scores: Scores = Field(default_factory=Scores)


class Payload(BaseModel):
    model_config = ConfigDict(extra="allow")
    type: str


class Message(BaseModel):
    envelope: Envelope
    payload: Payload
