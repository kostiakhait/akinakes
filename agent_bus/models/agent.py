# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class Capabilities(BaseModel):
    model_config = ConfigDict(extra="allow")
    role: Optional[str] = None
    specialization: List[str] = []
    domains: List[str] = []
    description: Optional[str] = None


class AgentDescriptor(BaseModel):
    uid: str
    version: str
    groups: List[str] = []
    pipelines: List[str] = []
    capabilities: Capabilities
