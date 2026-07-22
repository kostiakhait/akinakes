# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations
import uuid
from datetime import datetime
from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class AgentRecord(BaseModel):
    uid: str
    role: str
    specialization: List[str] = Field(default_factory=list)
    scope: Literal["universal", "workspace", "project", "task"] = "workspace"
    status: Literal["active", "inactive"] = "inactive"
    deployment_mode: Literal["unmanaged", "managed"] = "unmanaged"
    description: Optional[str] = None
    personal_office_member: bool = False
    source_code: Optional[str] = None   # legacy single-file agents
    module_path: Optional[str] = None   # path to unpacked module directory on disk
    token: str = Field(default_factory=lambda: uuid.uuid4().hex)
    owner: Optional[str] = None
    last_seen: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class RegisterRequest(BaseModel):
    uid: str
    role: str
    specialization: List[str] = Field(default_factory=list)
    scope: Literal["universal", "workspace", "project", "task"] = "workspace"
    deployment_mode: Literal["unmanaged", "managed"] = "unmanaged"
    description: Optional[str] = None
    personal_office_member: bool = False
    source_code: Optional[str] = None
    owner: Optional[str] = None


class PatchRequest(BaseModel):
    status: Optional[Literal["active", "inactive"]] = None
    deployment_mode: Optional[Literal["unmanaged", "managed"]] = None
    source_code: Optional[str] = None
    scope: Optional[Literal["universal", "workspace", "project", "task"]] = None
