# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

from models.message import Message
from storage.db import get_connection


def save_message(message: Message) -> None:
    env = message.envelope
    route_first = env.routing.route[0] if env.routing.route else None
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO messages
                (messageId, chainId, parentId, senderUid, createdAt, expiresAt,
                 payloadType, producedBy, returnTo, routeFirst, rawJson)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                env.messageId,
                env.chainId,
                env.parentId,
                env.senderUid,
                env.lifecycle.createdAt.isoformat(),
                env.lifecycle.expiresAt.isoformat(),
                message.payload.type,
                env.trace.producedBy,
                env.routing.returnTo,
                route_first,
                message.model_dump_json(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_active_messages() -> List[Dict]:
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM messages WHERE expiresAt > ?", (now,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def delete_expired() -> int:
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM messages WHERE expiresAt < ?", (now,)
        )
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def get_messages_by_chain(
    chain_id: str,
    payload_type: Optional[str],
    produced_by: Optional[str],
    return_to: Optional[str],
    limit: int,
) -> List[Dict]:
    query = "SELECT * FROM messages WHERE chainId = ?"
    params: List = [chain_id]

    if payload_type:
        query += " AND payloadType = ?"
        params.append(payload_type)
    if produced_by:
        query += " AND producedBy = ?"
        params.append(produced_by)
    if return_to is not None:
        query += " AND returnTo = ?"
        params.append(return_to)

    query += " ORDER BY createdAt ASC LIMIT ?"
    params.append(limit)

    conn = get_connection()
    try:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
