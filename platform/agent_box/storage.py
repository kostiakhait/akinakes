# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from models import BoxAgent

DB_PATH = Path(os.getenv("DB_PATH", str(Path(__file__).parent / "agent_box.db")))


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS box_agents (
                uid          TEXT PRIMARY KEY,
                image_tag    TEXT NOT NULL,
                container_id TEXT,
                status       TEXT NOT NULL DEFAULT 'loaded',
                env          TEXT NOT NULL DEFAULT '{}',
                error        TEXT,
                created_at   TEXT NOT NULL,
                updated_at   TEXT NOT NULL
            )
        """)


def _row(row: tuple) -> BoxAgent:
    uid, image_tag, container_id, status, env, error, created_at, updated_at = row
    return BoxAgent(
        uid=uid, image_tag=image_tag, container_id=container_id,
        status=status, env=json.loads(env), error=error,
        created_at=datetime.fromisoformat(created_at),
        updated_at=datetime.fromisoformat(updated_at),
    )


def save(agent: BoxAgent) -> None:
    agent.updated_at = datetime.utcnow()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO box_agents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                agent.uid, agent.image_tag, agent.container_id,
                agent.status, json.dumps(agent.env), agent.error,
                agent.created_at.isoformat(), agent.updated_at.isoformat(),
            ),
        )


def get(uid: str) -> Optional[BoxAgent]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT * FROM box_agents WHERE uid = ?", (uid,)
        ).fetchone()
    return _row(row) if row else None


def list_all() -> List[BoxAgent]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT * FROM box_agents ORDER BY created_at"
        ).fetchall()
    return [_row(r) for r in rows]


def delete(uid: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("DELETE FROM box_agents WHERE uid = ?", (uid,))
    return cur.rowcount > 0
