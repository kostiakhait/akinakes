# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from models import AgentRecord
import logging
logger = logging.getLogger(__name__)

DB_PATH      = Path(os.getenv("DB_PATH",      str(Path(__file__).parent / "agent_registry.db")))
MODULES_DIR  = Path(os.getenv("MODULES_DIR",  str(Path(__file__).parent / "data" / "agents")))


def init_db() -> None:
    MODULES_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agents (
                uid                    TEXT PRIMARY KEY,
                role                   TEXT NOT NULL,
                specialization         TEXT NOT NULL DEFAULT '[]',
                scope                  TEXT NOT NULL DEFAULT 'workspace',
                status                 TEXT NOT NULL DEFAULT 'inactive',
                deployment_mode        TEXT NOT NULL DEFAULT 'unmanaged',
                description            TEXT,
                personal_office_member INTEGER NOT NULL DEFAULT 0,
                source_code            TEXT,
                module_path            TEXT,
                token                  TEXT NOT NULL,
                owner                  TEXT,
                last_seen              TEXT,
                created_at             TEXT NOT NULL
            )
        """)
        # Migrate existing DBs that pre-date later columns
        cols = {r[1] for r in conn.execute("PRAGMA table_info(agents)").fetchall()}
        if "module_path" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN module_path TEXT")
        if "description" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN description TEXT")
        if "personal_office_member" not in cols:
            conn.execute(
                "ALTER TABLE agents ADD COLUMN personal_office_member INTEGER NOT NULL DEFAULT 0"
            )


# ── Module storage ─────────────────────────────────────────────────────────────

def save_module(uid: str, zip_bytes: bytes) -> Path:
    """Unpack *zip_bytes* into MODULES_DIR/{uid}/, update contracts, return path."""
    import sys
    # agent_lib may not be on sys.path when running inside the service container
    _ensure_agent_lib()

    from agent_lib.module import unpack_module, update_manifest_contracts

    module_dir = MODULES_DIR / uid
    if module_dir.exists():
        shutil.rmtree(module_dir)
    unpack_module(zip_bytes, module_dir)
    try:
        update_manifest_contracts(module_dir)
    except Exception as exc:
        logger.error("unhandled exception: %s", exc, exc_info=True)
        pass  # contracts update is best-effort
    return module_dir


def get_module_dir(uid: str) -> Optional[Path]:
    agent = get_agent(uid)
    if not agent or not agent.module_path:
        return None
    p = Path(agent.module_path)
    return p if p.exists() else None


def delete_module(uid: str) -> None:
    module_dir = MODULES_DIR / uid
    if module_dir.exists():
        shutil.rmtree(module_dir)


def _ensure_agent_lib() -> None:
    """Add agent_lib to sys.path if not already importable."""
    import sys
    try:
        import agent_lib  # noqa: F401
    except ImportError:
        root = Path(__file__).parent.parent.parent
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))


# ── SQLite CRUD ────────────────────────────────────────────────────────────────

def _row_to_agent(row: tuple) -> AgentRecord:
    (uid, role, spec, scope, status, mode, description, personal_office_member,
     src, module_path, token, owner, last_seen, created_at) = row
    return AgentRecord(
        uid=uid,
        role=role,
        specialization=json.loads(spec),
        scope=scope,
        status=status,
        deployment_mode=mode,
        description=description,
        personal_office_member=bool(personal_office_member),
        source_code=src,
        module_path=module_path,
        token=token,
        owner=owner,
        last_seen=datetime.fromisoformat(last_seen) if last_seen else None,
        created_at=datetime.fromisoformat(created_at),
    )


def save_agent(agent: AgentRecord) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """INSERT OR REPLACE INTO agents
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                agent.uid,
                agent.role,
                json.dumps(agent.specialization),
                agent.scope,
                agent.status,
                agent.deployment_mode,
                agent.description,
                int(agent.personal_office_member),
                agent.source_code,
                agent.module_path,
                agent.token,
                agent.owner,
                agent.last_seen.isoformat() if agent.last_seen else None,
                agent.created_at.isoformat(),
            ),
        )


def get_agent(uid: str) -> Optional[AgentRecord]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT * FROM agents WHERE uid = ?", (uid,)
        ).fetchone()
    return _row_to_agent(row) if row else None


def get_agent_by_token(token: str) -> Optional[AgentRecord]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT * FROM agents WHERE token = ?", (token,)
        ).fetchone()
    return _row_to_agent(row) if row else None


def list_agents(scope: Optional[str] = None,
                status: Optional[str] = None) -> List[AgentRecord]:
    conditions, params = [], []
    if scope:
        conditions.append("scope = ?")
        params.append(scope)
    if status:
        conditions.append("status = ?")
        params.append(status)
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            f"SELECT * FROM agents{where} ORDER BY created_at", params
        ).fetchall()
    return [_row_to_agent(r) for r in rows]


def delete_agent(uid: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("DELETE FROM agents WHERE uid = ?", (uid,))
    return cur.rowcount > 0


def touch_last_seen(uid: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "UPDATE agents SET last_seen = ?, status = 'active' WHERE uid = ?",
            (datetime.utcnow().isoformat(), uid),
        )
    return cur.rowcount > 0
