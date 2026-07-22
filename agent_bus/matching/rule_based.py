# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from typing import List, Optional

from matching.base import BaseMatcher, MatchResult
from models.agent import AgentDescriptor
from models.message import Message


class RuleBasedMatcher(BaseMatcher):

    def _hard_filter(
        self,
        message: Message,
        agent: AgentDescriptor,
        delivered_agents: List[str],
        delivery_count: int,
    ) -> bool:
        """Return False to reject, True to pass."""
        env = message.envelope
        routing = env.routing

        # Explicit route: only the first hop may claim this message
        if routing.route and routing.route[0] != agent.uid:
            return False

        # Target-agent whitelist
        if routing.targetAgentUids and agent.uid not in routing.targetAgentUids:
            return False

        # Target-group whitelist
        if routing.targetGroups and not (set(routing.targetGroups) & set(agent.groups)):
            return False

        # Target-pipeline whitelist
        if routing.targetPipelines and not (set(routing.targetPipelines) & set(agent.pipelines)):
            return False

        # Already delivered to this agent
        if agent.uid in delivered_agents:
            return False

        # Delivery cap reached
        if routing.maxDeliveries is not None and delivery_count >= routing.maxDeliveries:
            return False

        # No route and returnTo set → only the returnTo recipient may claim it
        if not routing.route and routing.returnTo and agent.uid != routing.returnTo:
            return False

        # Scope: roles filter — if message targets specific roles, agent must match
        if env.scope.roles and agent.capabilities.role not in env.scope.roles:
            return False

        return True

    def _scope_score(self, message: Message, agent: AgentDescriptor) -> float:
        score = 0.0
        scope = message.envelope.scope
        caps = agent.capabilities

        # Role match
        if scope.roles and caps.role and caps.role in scope.roles:
            score += 0.5

        # Specialization match
        if scope.specialization and set(scope.specialization) & set(caps.specialization):
            score += 0.3

        # Any word from payload.type appears in capabilities.description
        if caps.description:
            words = set(message.payload.type.lower().split())
            desc_lower = caps.description.lower()
            if any(w in desc_lower for w in words):
                score += 0.2

        return min(score, 1.0)

    def match(
        self,
        message: Message,
        agent: AgentDescriptor,
        delivered_agents: List[str],
        delivery_count: int,
    ) -> Optional[MatchResult]:
        if not self._hard_filter(message, agent, delivered_agents, delivery_count):
            return None

        score = self._scope_score(message, agent)
        reason = f"scope_score={score:.2f}"
        return MatchResult(match_score=score, match_reason=reason)
