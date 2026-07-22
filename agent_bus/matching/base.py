# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from models.message import Message
    from models.agent import AgentDescriptor


class MatchResult:
    def __init__(self, match_score: float, match_reason: str):
        self.match_score = match_score
        self.match_reason = match_reason


class BaseMatcher(ABC):
    @abstractmethod
    def match(
        self,
        message: Message,
        agent: AgentDescriptor,
        delivered_agents: List[str],
        delivery_count: int,
    ) -> Optional[MatchResult]:
        """Return None if hard-filtered out, MatchResult otherwise."""
        ...
