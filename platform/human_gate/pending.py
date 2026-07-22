# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import sqlite3
import json
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

DB_PATH = Path(__file__).parent / "human_gate_pending.db"
DEFAULT_TIMEOUT_SECONDS = 3600


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pending (
                proposal_id  TEXT PRIMARY KEY,
                message_json TEXT NOT NULL,
                expires_at   TEXT NOT NULL,
                created_at   TEXT NOT NULL
            )
        """)


def park(message: Dict[str, Any], timeout: int = DEFAULT_TIMEOUT_SECONDS) -> str:
    proposal_id = "p_" + str(uuid4())[:8]
    expires_at = (datetime.utcnow() + timedelta(seconds=timeout)).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO pending VALUES (?, ?, ?, ?)",
            (proposal_id, json.dumps(message), expires_at, datetime.utcnow().isoformat()),
        )
    return proposal_id


def get(proposal_id: str) -> Optional[Dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT message_json FROM pending WHERE proposal_id = ?",
            (proposal_id,),
        ).fetchone()
    return json.loads(row[0]) if row else None


def remove(proposal_id: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM pending WHERE proposal_id = ?", (proposal_id,))


def list_active() -> list:
    now = datetime.utcnow().isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT proposal_id, message_json, expires_at FROM pending WHERE expires_at > ?",
            (now,),
        ).fetchall()
    return [
        {"proposal_id": r[0], "message": json.loads(r[1]), "expires_at": r[2]}
        for r in rows
    ]


def expire_old() -> None:
    now = datetime.utcnow().isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM pending WHERE expires_at <= ?", (now,))
