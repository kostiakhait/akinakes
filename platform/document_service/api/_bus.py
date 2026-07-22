# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Shared bus event publisher for Document Service."""
import uuid
import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

BUS_URL   = "http://localhost:8000"
AGENT_UID = "documentService"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def publish_event(payload: dict, chain_id: Optional[str] = None) -> bool:
    """Fire-and-forget: publish a document event to the Agent Bus."""
    payload.setdefault("source", "document_service")
    payload.setdefault("timestamp", _now())
    try:
        msg = {
            "envelope": {
                "messageId": str(uuid.uuid4()),
                "chainId": chain_id or str(uuid.uuid4()),
                "senderUid": AGENT_UID,
                "routing": {
                    "route": [], "returnTo": None,
                    "targetAgentUids": [], "targetGroups": [],
                    "targetPipelines": [], "maxDeliveries": None, "clientTag": None,
                },
                "scope": {"roles": [], "domains": [], "specialization": [], "stage": []},
                "lifecycle": {"ttlSeconds": 86400, "createdAt": None, "expiresAt": None},
                "trace": {"producedBy": AGENT_UID, "path": []},
                "scores": {"matchScore": None, "selfScore": None},
            },
            "payload": payload,
        }
        resp = httpx.post(f"{BUS_URL}/publish", json=msg, timeout=3.0)
        ok = resp.status_code == 200
        if ok:
            logger.info("bus event doc_id=%s type=%s source=document_service",
                        payload.get("doc_id", ""), payload.get("type", ""))
        return ok
    except Exception as exc:
        logger.warning("bus event publish failed type=%s: %s",
                       payload.get("type", ""), exc)
        return False
