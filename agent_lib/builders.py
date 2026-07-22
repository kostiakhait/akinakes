# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

##############################################################################
#### Message / agent descriptor builders                                  ####
##############################################################################
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4


def make_message(
    sender_uid: str,
    payload_type: str,
    chain_id: Optional[str] = None,
    parent_id: Optional[str] = None,
    ttl_seconds: int = 600,
    # routing
    route: Optional[List[str]] = None,
    return_to: Optional[str] = None,
    target_agent_uids: Optional[List[str]] = None,
    target_groups: Optional[List[str]] = None,
    target_pipelines: Optional[List[str]] = None,
    max_deliveries: Optional[int] = None,
    client_tag: Optional[str] = None,
    # scope
    roles: Optional[List[str]] = None,
    domains: Optional[List[str]] = None,
    specialization: Optional[List[str]] = None,
    stage: Optional[List[str]] = None,
    # extra payload fields (merged into payload dict)
    **payload_extra: Any,
) -> Dict[str, Any]:
    """Build a message dict ready to pass to AgentBusClient.publish()."""
    now = datetime.now(timezone.utc)
    chain_id = chain_id or str(uuid4())

    return {
        "envelope": {
            "messageId": str(uuid4()),
            "chainId": chain_id,
            "parentId": parent_id,
            "senderUid": sender_uid,
            "scope": {
                "roles": roles or [],
                "domains": domains or [],
                "specialization": specialization or [],
                "stage": stage or [],
            },
            "routing": {
                "targetAgentUids": target_agent_uids or [],
                "targetGroups": target_groups or [],
                "targetPipelines": target_pipelines or [],
                "route": route or [],
                "returnTo": return_to,
                "maxDeliveries": max_deliveries,
                "clientTag": client_tag,
            },
            "lifecycle": {
                "ttlSeconds": ttl_seconds,
                "createdAt": now.isoformat(),
                "expiresAt": None,
            },
            "trace": {
                "producedBy": sender_uid,
                "path": [],
            },
            "scores": {"matchScore": None, "selfScore": None},
        },
        "payload": {"type": payload_type, **payload_extra},
    }


def make_reply(
    original_message: Dict[str, Any],
    sender_uid: str,
    payload_type: str,
    pop_route: bool = True,
    **payload_extra: Any,
) -> Dict[str, Any]:
    """Build a reply to an existing message.

    - Inherits chainId from the original.
    - Sets parentId to original messageId.
    - Pops the first element from route (handoff semantics).
    - Inherits returnTo so the chain can complete back to the caller.
    """
    orig_env = original_message["envelope"]
    orig_routing = orig_env.get("routing", {})
    orig_lifecycle = orig_env.get("lifecycle", {})

    route = list(orig_routing.get("route", []))
    if pop_route and route:
        route = route[1:]  # consume current hop

    return make_message(
        sender_uid=sender_uid,
        payload_type=payload_type,
        chain_id=orig_env["chainId"],
        parent_id=orig_env["messageId"],
        ttl_seconds=orig_lifecycle.get("ttlSeconds", 600),
        route=route,
        return_to=orig_routing.get("returnTo"),
        **payload_extra,
    )


def make_agent(
    uid: str,
    version: str = "1.0.0",
    role: Optional[str] = None,
    specialization: Optional[List[str]] = None,
    domains: Optional[List[str]] = None,
    description: Optional[str] = None,
    groups: Optional[List[str]] = None,
    pipelines: Optional[List[str]] = None,
    personal_office_member: bool = False,
) -> Dict[str, Any]:
    """Build an agent descriptor dict for use in poll requests."""
    return {
        "uid": uid,
        "version": version,
        "groups": groups or [],
        "pipelines": pipelines or [],
        "capabilities": {
            "role": role,
            "specialization": specialization or [],
            "domains": domains or [],
            "description": description,
            "personal_office_member": personal_office_member,
        },
    }
