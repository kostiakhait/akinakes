# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from models import (
    ACLRule, RuleCreate, RuleKey,
    Ancestor, CheckRequest, CheckResponse,
    Profile, ProfileCreate, ProfileRule,
    SubjectProfile, SubjectProfileAssign,
)

DB_PATH = Path(os.getenv("DB_PATH", str(Path(__file__).parent / "acl.db")))

_BUILT_IN_PROFILES = [
    {
        "name": "superadmin",
        "scope_type": "global",
        "description": "Full control over all objects globally.",
        "rules": [
            {"object_type": "*", "operation": "read",       "effect": "allow"},
            {"object_type": "*", "operation": "write",      "effect": "allow"},
            {"object_type": "*", "operation": "delete",     "effect": "allow"},
            {"object_type": "*", "operation": "use",        "effect": "allow"},
            {"object_type": "*", "operation": "create",     "effect": "allow"},
            {"object_type": "*", "operation": "deploy",     "effect": "allow"},
            {"object_type": "*", "operation": "manage_acl", "effect": "allow"},
            {"object_type": "*", "operation": "admin",      "effect": "allow"},
        ],
    },
    {
        "name": "project_owner",
        "scope_type": "project",
        "description": "Full control within their project, including ACL management.",
        "rules": [
            {"object_type": "*", "operation": "read",       "effect": "allow"},
            {"object_type": "*", "operation": "write",      "effect": "allow"},
            {"object_type": "*", "operation": "delete",     "effect": "allow"},
            {"object_type": "*", "operation": "use",        "effect": "allow"},
            {"object_type": "*", "operation": "create",     "effect": "allow"},
            {"object_type": "*", "operation": "deploy",     "effect": "allow"},
            {"object_type": "*", "operation": "manage_acl", "effect": "allow"},
            {"object_type": "*", "operation": "admin",      "effect": "allow"},
        ],
    },
    {
        "name": "bureau_chief",
        "scope_type": "bureau",
        "description": "Full control within their bureau, including ACL management.",
        "rules": [
            {"object_type": "*", "operation": "read",       "effect": "allow"},
            {"object_type": "*", "operation": "write",      "effect": "allow"},
            {"object_type": "*", "operation": "delete",     "effect": "allow"},
            {"object_type": "*", "operation": "use",        "effect": "allow"},
            {"object_type": "*", "operation": "create",     "effect": "allow"},
            {"object_type": "*", "operation": "deploy",     "effect": "allow"},
            {"object_type": "*", "operation": "manage_acl", "effect": "allow"},
            {"object_type": "*", "operation": "admin",      "effect": "allow"},
        ],
    },
    {
        "name": "employee",
        "scope_type": "bureau",
        "description": "No default permissions; all rights granted explicitly.",
        "rules": [],
    },
]


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS acl_rules (
                subject_uid TEXT NOT NULL,
                object_type TEXT NOT NULL,
                object_id   TEXT NOT NULL,
                operation   TEXT NOT NULL,
                effect      TEXT NOT NULL,
                set_by      TEXT NOT NULL,
                updated_at  TEXT NOT NULL,
                PRIMARY KEY (subject_uid, object_type, object_id, operation)
            );

            CREATE TABLE IF NOT EXISTS profiles (
                name        TEXT PRIMARY KEY,
                scope_type  TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                rules_json  TEXT NOT NULL DEFAULT '[]'
            );

            CREATE TABLE IF NOT EXISTS subject_profiles (
                subject_uid  TEXT NOT NULL,
                profile_name TEXT NOT NULL,
                scope_type   TEXT NOT NULL,
                scope_id     TEXT,
                granted_by   TEXT NOT NULL,
                created_at   TEXT NOT NULL,
                PRIMARY KEY (subject_uid, profile_name, scope_type, scope_id)
            );
        """)
        # Seed built-in profiles (insert or ignore — never overwrite custom)
        for p in _BUILT_IN_PROFILES:
            conn.execute(
                "INSERT OR IGNORE INTO profiles (name, scope_type, description, rules_json) "
                "VALUES (?, ?, ?, ?)",
                (p["name"], p["scope_type"], p["description"], json.dumps(p["rules"])),
            )


# ── ACL Rules ──────────────────────────────────────────────────────────────────

def upsert_rule(req: RuleCreate) -> ACLRule:
    now = datetime.utcnow().isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """INSERT INTO acl_rules (subject_uid, object_type, object_id, operation,
                                      effect, set_by, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(subject_uid, object_type, object_id, operation)
               DO UPDATE SET effect=excluded.effect,
                             set_by=excluded.set_by,
                             updated_at=excluded.updated_at""",
            (req.subject_uid, req.object_type, req.object_id,
             req.operation, req.effect, req.set_by, now),
        )
    return ACLRule(**req.model_dump(), updated_at=datetime.fromisoformat(now))


def delete_rule(key: RuleKey) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "DELETE FROM acl_rules WHERE subject_uid=? AND object_type=? "
            "AND object_id=? AND operation=?",
            (key.subject_uid, key.object_type, key.object_id, key.operation),
        )
    return cur.rowcount > 0


def list_rules(subject_uid: Optional[str] = None,
               object_type: Optional[str] = None,
               object_id: Optional[str] = None) -> List[ACLRule]:
    clauses, params = [], []
    if subject_uid:
        clauses.append("subject_uid = ?"); params.append(subject_uid)
    if object_type:
        clauses.append("object_type = ?"); params.append(object_type)
    if object_id:
        clauses.append("object_id = ?");   params.append(object_id)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            f"SELECT * FROM acl_rules {where} ORDER BY updated_at DESC", params
        ).fetchall()
    return [_row_to_rule(r) for r in rows]


def _get_rule(subject_uid: str, object_type: str,
              object_id: str, operation: str) -> Optional[ACLRule]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT * FROM acl_rules WHERE subject_uid=? AND object_type=? "
            "AND object_id=? AND operation=?",
            (subject_uid, object_type, object_id, operation),
        ).fetchone()
    return _row_to_rule(row) if row else None


def _row_to_rule(row: tuple) -> ACLRule:
    uid, ot, oid, op, effect, set_by, updated_at = row
    return ACLRule(
        subject_uid=uid, object_type=ot, object_id=oid,
        operation=op, effect=effect, set_by=set_by,
        updated_at=datetime.fromisoformat(updated_at),
    )


# ── Permission check ───────────────────────────────────────────────────────────

def check_permission(req: CheckRequest) -> CheckResponse:
    # 1. Explicit rule on the exact object
    rule = _get_rule(req.subject_uid, req.object_type, req.object_id, req.operation)
    if rule:
        return CheckResponse(
            allowed=rule.effect == "allow",
            reason=f"explicit_{rule.effect}",
        )

    # 2. Explicit rule on any ancestor (nearest first)
    for ancestor in req.object_ancestors:
        rule = _get_rule(req.subject_uid, ancestor.object_type,
                         ancestor.object_id, req.operation)
        if rule:
            return CheckResponse(
                allowed=rule.effect == "allow",
                reason=f"inherited_{rule.effect}:{ancestor.object_type}/{ancestor.object_id}",
            )

    # 3. Profile rules (subject's profiles whose scope covers this object)
    profiles = _get_subject_profiles_internal(req.subject_uid)
    for sp in profiles:
        if not _scope_covers(sp, req.object_type, req.object_id, req.object_ancestors):
            continue
        profile = _get_profile_internal(sp["profile_name"])
        if not profile:
            continue
        for pr in profile["rules"]:
            op_match   = pr["operation"]   in (req.operation, "*")
            type_match = pr["object_type"] in (req.object_type, "*")
            if op_match and type_match:
                return CheckResponse(
                    allowed=pr["effect"] == "allow",
                    reason=f"profile:{sp['profile_name']}:{pr['effect']}",
                )

    return CheckResponse(allowed=False, reason="default_deny")


def _scope_covers(sp: dict, object_type: str, object_id: str,
                  ancestors: List[Ancestor]) -> bool:
    """Return True if subject_profile sp's scope contains the object."""
    if sp["scope_type"] == "global":
        return True
    # Direct match
    if sp["scope_type"] == object_type and sp["scope_id"] == object_id:
        return True
    # Ancestor match
    return any(
        a.object_type == sp["scope_type"] and a.object_id == sp["scope_id"]
        for a in ancestors
    )


# ── Profiles ───────────────────────────────────────────────────────────────────

def create_profile(req: ProfileCreate) -> Profile:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO profiles (name, scope_type, description, rules_json) "
            "VALUES (?, ?, ?, ?)",
            (req.name, req.scope_type, req.description, json.dumps(
                [r.model_dump() for r in req.rules]
            )),
        )
    return Profile(**req.model_dump())


def list_profiles() -> List[Profile]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("SELECT * FROM profiles ORDER BY name").fetchall()
    return [_row_to_profile(r) for r in rows]


def get_profile(name: str) -> Optional[Profile]:
    p = _get_profile_internal(name)
    if p is None:
        return None
    return Profile(
        name=p["name"], scope_type=p["scope_type"],
        description=p["description"],
        rules=[ProfileRule(**r) for r in p["rules"]],
    )


def _get_profile_internal(name: str) -> Optional[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT name, scope_type, description, rules_json FROM profiles WHERE name=?",
            (name,),
        ).fetchone()
    if not row:
        return None
    return {"name": row[0], "scope_type": row[1],
            "description": row[2], "rules": json.loads(row[3])}


def _row_to_profile(row: tuple) -> Profile:
    name, scope_type, description, rules_json = row
    return Profile(
        name=name, scope_type=scope_type, description=description,
        rules=[ProfileRule(**r) for r in json.loads(rules_json)],
    )


# ── Subject profiles ───────────────────────────────────────────────────────────

def assign_profile(uid: str, req: SubjectProfileAssign) -> SubjectProfile:
    now = datetime.utcnow().isoformat()
    scope_id = req.scope_id or ""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """INSERT INTO subject_profiles
               (subject_uid, profile_name, scope_type, scope_id, granted_by, created_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(subject_uid, profile_name, scope_type, scope_id)
               DO UPDATE SET granted_by=excluded.granted_by,
                             created_at=excluded.created_at""",
            (uid, req.profile_name, req.scope_type, scope_id, req.granted_by, now),
        )
    return SubjectProfile(
        subject_uid=uid, profile_name=req.profile_name,
        scope_type=req.scope_type, scope_id=req.scope_id,
        granted_by=req.granted_by, created_at=datetime.fromisoformat(now),
    )


def revoke_profile(uid: str, profile_name: str,
                   scope_type: str, scope_id: Optional[str]) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "DELETE FROM subject_profiles WHERE subject_uid=? AND profile_name=? "
            "AND scope_type=? AND scope_id=?",
            (uid, profile_name, scope_type, scope_id or ""),
        )
    return cur.rowcount > 0


def list_subject_profiles(uid: str) -> List[SubjectProfile]:
    rows = _get_subject_profiles_internal(uid)
    return [
        SubjectProfile(
            subject_uid=uid,
            profile_name=r["profile_name"],
            scope_type=r["scope_type"],
            scope_id=r["scope_id"] or None,
            granted_by=r["granted_by"],
            created_at=datetime.fromisoformat(r["created_at"]),
        )
        for r in rows
    ]


def _get_subject_profiles_internal(uid: str) -> List[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT profile_name, scope_type, scope_id, granted_by, created_at "
            "FROM subject_profiles WHERE subject_uid=?",
            (uid,),
        ).fetchall()
    return [
        {"profile_name": r[0], "scope_type": r[1], "scope_id": r[2],
         "granted_by": r[3], "created_at": r[4]}
        for r in rows
    ]
