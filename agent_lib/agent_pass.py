# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Publish an explicit 'agent.pass' signal to chatSecretary.

Specialist agents call publish_pass() when SkillMatcher returns None so that
Secretary can advance the sequential orchestration queue immediately, instead
of waiting for the full AGENT_TRIGGER_TIMEOUT (24 s).
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

_SECRETARY_UID = "chatSecretary"


def publish_pass(
    room_id: str,
    agent_uid: str,
    chain_id: str | None,
    loop,
) -> None:
    """Signal Secretary that this agent has no response for the current message."""
    now = datetime.now(timezone.utc).isoformat()
    loop.publish({
        "envelope": {
            "messageId": str(uuid4()),
            "chainId":   chain_id or str(uuid4()),
            "parentId":  None,
            "senderUid": agent_uid,
            "scope":     {"roles": [], "domains": [], "specialization": [], "stage": []},
            "routing": {
                "targetAgentUids": [_SECRETARY_UID],
                "targetGroups":    [],
                "targetPipelines": [],
                "route":           [],
                "returnTo":        None,
                "maxDeliveries":   None,
                "clientKey":       None,
            },
            "lifecycle": {"ttlSeconds": 60, "createdAt": now, "expiresAt": None},
            "trace":     {"producedBy": agent_uid, "path": []},
        },
        "payload": {
            "type":      "agent.pass",
            "room_id":   room_id,
            "agent_uid": agent_uid,
        },
    })
