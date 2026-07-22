# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List
from uuid import uuid4

from storage.db import get_connection


def record_delivery(
    message_id: str,
    agent_uid: str,
    agent_version: str,
    match_score: float,
) -> str:
    delivery_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO deliveries
                (deliveryId, messageId, agentUid, agentVersion, deliveredAt, matchScore)
            VALUES (?,?,?,?,?,?)
            """,
            (delivery_id, message_id, agent_uid, agent_version, now, match_score),
        )
        conn.commit()
    finally:
        conn.close()
    return delivery_id


def get_delivery_count(message_id: str) -> int:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM deliveries WHERE messageId = ?", (message_id,)
        ).fetchone()
        return row[0]
    finally:
        conn.close()


def get_agents_delivered_to(message_id: str) -> List[str]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT agentUid FROM deliveries WHERE messageId = ?", (message_id,)
        ).fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()


def get_recent_deliveries(limit: int) -> List[Dict]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM deliveries ORDER BY deliveredAt DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
