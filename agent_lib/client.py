# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

##############################################################################
#### AgentBusClient — low-level HTTP transport for Agent Bus              ####
##############################################################################
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import requests


class AgentBusClient:
    """Raw HTTP client for the Agent Bus server."""

    def __init__(self, base_url: str = "http://localhost:8000", timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    # ------------------------------------------------------------------
    # Core API
    # ------------------------------------------------------------------

    def publish(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """POST /messages/publish — put a message on the bus."""
        resp = requests.post(
            f"{self.base_url}/messages/publish",
            json=message,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def poll(
        self,
        agent: Dict[str, Any],
        limit: int = 10,
        wait_seconds: int = 0,
    ) -> Dict[str, Any]:
        """POST /messages/poll — fetch messages addressed to this agent.

        wait_seconds > 0 → long-poll: server holds the connection until a
        message arrives or the deadline is reached.
        """
        resp = requests.post(
            f"{self.base_url}/messages/poll",
            json={"agent": agent, "limit": limit, "waitSeconds": wait_seconds},
            timeout=self.timeout + wait_seconds + 5,
        )
        resp.raise_for_status()
        return resp.json()

    def query(
        self,
        receiver_uid: str,
        chain_id: Optional[str] = None,
        payload_type: Optional[str] = None,
        produced_by: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """POST /messages/query — retrieve chain history."""
        body: Dict[str, Any] = {"receiverUid": receiver_uid, "limit": limit}
        if chain_id:
            body["chainId"] = chain_id
        if payload_type:
            body["payloadType"] = payload_type
        if produced_by:
            body["producedBy"] = produced_by

        resp = requests.post(
            f"{self.base_url}/messages/query",
            json=body,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json().get("messages", [])

    # ------------------------------------------------------------------
    # Debug helpers
    # ------------------------------------------------------------------

    def debug_active(self) -> List[Dict[str, Any]]:
        resp = requests.get(f"{self.base_url}/debug/messages/active", timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def debug_deliveries(self) -> List[Dict[str, Any]]:
        resp = requests.get(f"{self.base_url}/debug/deliveries", timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()
