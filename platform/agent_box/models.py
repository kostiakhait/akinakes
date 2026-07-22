# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations
from datetime import datetime
from typing import Dict, Literal, Optional
from pydantic import BaseModel, Field


class BoxAgent(BaseModel):
    uid: str
    image_tag: str
    container_id: Optional[str] = None
    status: Literal["loaded", "running", "stopped", "error"] = "loaded"
    env: Dict[str, str] = Field(default_factory=dict)
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class LoadRequest(BaseModel):
    uid: str
    source_code: Optional[str] = None   # legacy single-file agents
    zip_b64: Optional[str] = None       # base64-encoded module zip
    env: Dict[str, str] = Field(default_factory=dict)


class StartRequest(BaseModel):
    env: Dict[str, str] = Field(default_factory=dict)


class StatusResponse(BaseModel):
    uid: str
    status: str
    container_id: Optional[str]
    error: Optional[str]
    logs: Optional[str] = None
