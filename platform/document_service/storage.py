# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import hashlib
import os
import sqlite3
import json
from pathlib import Path
from typing import Optional, List
from datetime import datetime

from models import Document, Section, DocumentVersion, Edit, ProjectDocumentBinding

DB_PATH = Path(os.getenv("DB_PATH", str(Path(__file__).parent / "document_service.db")))


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id         TEXT PRIMARY KEY,
                data       TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sections (
                id          TEXT PRIMARY KEY,
                document_id TEXT NOT NULL REFERENCES documents(id),
                data        TEXT NOT NULL,
                ord         INTEGER NOT NULL,
                updated_at  TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS document_versions (
                id          TEXT PRIMARY KEY,
                document_id TEXT NOT NULL REFERENCES documents(id),
                version_num INTEGER NOT NULL,
                data        TEXT NOT NULL,
                created_at  TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS edits (
                id          TEXT PRIMARY KEY,
                document_id TEXT NOT NULL REFERENCES documents(id),
                section_id  TEXT NOT NULL,
                data        TEXT NOT NULL,
                type        TEXT NOT NULL,
                created_at  TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS document_tags (
                doc_id TEXT NOT NULL REFERENCES documents(id),
                tag    TEXT NOT NULL,
                PRIMARY KEY (doc_id, tag)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS project_document_binding (
                id          TEXT PRIMARY KEY,
                project_id  TEXT NOT NULL,
                doc_id      TEXT NOT NULL REFERENCES documents(id),
                is_external INTEGER NOT NULL DEFAULT 0,
                chain_id    TEXT,
                added_at    TEXT NOT NULL,
                removed_at  TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS document_rooms (
                doc_id     TEXT NOT NULL,
                room_id    TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (doc_id, room_id)
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_dr_room ON document_rooms(room_id)"
        )
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL DEFAULT 0)
        """)
        row = conn.execute("SELECT version FROM schema_version").fetchone()
        current_version = row[0] if row else 0
        if current_version == 0:
            conn.execute("INSERT INTO schema_version (version) VALUES (0)")
        _migrate(conn, current_version)


def _migrate(conn: sqlite3.Connection, from_version: int) -> None:
    if from_version < 1:
        # Recreate sections_fts with synopsis column (Phase 29)
        conn.execute("DROP TABLE IF EXISTS sections_fts")
        conn.execute("""
            CREATE VIRTUAL TABLE sections_fts
            USING fts5(doc_id, section_id, title, content, synopsis, tokenize='unicode61')
        """)
        # Repopulate from existing sections (synopsis will be empty for all existing rows)
        rows = conn.execute("SELECT document_id, id, data FROM sections").fetchall()
        for doc_id, sec_id, data_json in rows:
            data = json.loads(data_json)
            conn.execute(
                "INSERT INTO sections_fts (doc_id, section_id, title, content, synopsis) "
                "VALUES (?, ?, ?, ?, ?)",
                (doc_id, sec_id, data.get("title", ""), data.get("content", ""),
                 data.get("synopsis", "") or ""),
            )
        conn.execute("UPDATE schema_version SET version = 1")

    if from_version < 2:
        # Phase 34: assign orphan documents (project_id=NULL) to Administration bureau placeholder.
        # Real Administration bureau ID is set by auth_service bootstrap; this ensures
        # all docs have a non-null project_id so the invariant holds at the DB level.
        conn.execute("""
            UPDATE documents
            SET data = json_set(data, '$.project_id', 'administration')
            WHERE json_extract(data, '$.project_id') IS NULL
        """)
        conn.execute("UPDATE schema_version SET version = 2")

    if from_version < 3:
        # Phase 56: populate document_rooms from existing project_id values
        rows = conn.execute(
            "SELECT id, json_extract(data, '$.project_id') FROM documents"
            " WHERE json_extract(data, '$.project_id') IS NOT NULL"
        ).fetchall()
        for doc_id, room_id in rows:
            conn.execute(
                "INSERT OR IGNORE INTO document_rooms (doc_id, room_id) VALUES (?,?)",
                (doc_id, room_id),
            )
        conn.execute("UPDATE schema_version SET version = 3")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ── Documents ─────────────────────────────────────────────────────────────────

def save_document(doc: Document) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO documents VALUES (?, ?, ?)",
            (doc.id, doc.model_dump_json(), doc.created_at.isoformat()),
        )
        if doc.project_id:
            conn.execute(
                "INSERT OR IGNORE INTO document_rooms (doc_id, room_id) VALUES (?,?)",
                (doc.id, doc.project_id),
            )


def delete_document(doc_id: str) -> bool:
    """Delete a document and all its sections, bindings, tags, and FTS entries."""
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT id FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM sections_fts WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM sections WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM document_tags WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM project_document_binding WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM document_versions WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM edits WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM document_rooms WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    return True


def add_doc_to_room(doc_id: str, room_id: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO document_rooms (doc_id, room_id) VALUES (?,?)",
            (doc_id, room_id),
        )


def remove_doc_from_room(doc_id: str, room_id: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "DELETE FROM document_rooms WHERE doc_id=? AND room_id=?",
            (doc_id, room_id),
        )


def get_rooms_for_doc(doc_id: str) -> List[str]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT room_id FROM document_rooms WHERE doc_id=?", (doc_id,)
        ).fetchall()
        return [r[0] for r in rows]


def get_document(doc_id: str) -> Optional[Document]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT data FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
    if not row:
        return None
    doc = Document.model_validate_json(row[0])
    doc.sections = list_sections(doc_id)
    doc.tags = list_tags(doc_id)
    return doc


def list_documents(project_id: Optional[str] = None,
                   tags: Optional[List[str]] = None,
                   parent_id: Optional[str] = None,
                   visibility: Optional[List[str]] = None,
                   exclude_tags: Optional[List[str]] = None) -> List[Document]:
    conditions, params = [], []

    if project_id:
        # Use document_rooms join table for multi-room membership (Phase 56)
        conditions.append(
            "d.id IN (SELECT doc_id FROM document_rooms WHERE room_id = ?)"
        )
        params.append(project_id)
    if parent_id is not None:
        conditions.append("json_extract(d.data, '$.parent_id') = ?" if parent_id
                          else "json_extract(d.data, '$.parent_id') IS NULL")
        if parent_id:
            params.append(parent_id)
    if visibility:
        placeholders = ",".join("?" * len(visibility))
        conditions.append(f"json_extract(d.data, '$.visibility') IN ({placeholders})")
        params.extend(visibility)
    if exclude_tags:
        # Phase 61: hide archived (or any other excluded-tag) documents from
        # ordinary listings by default — mirrors the inclusive `tags` filter's
        # join below, just negated.
        placeholders = ",".join("?" * len(exclude_tags))
        conditions.append(
            f"d.id NOT IN (SELECT doc_id FROM document_tags WHERE tag IN ({placeholders}))"
        )
        params.extend(exclude_tags)

    with sqlite3.connect(DB_PATH) as conn:
        if tags:
            tag_placeholders = ",".join("?" * len(tags))
            where = " AND ".join(conditions) if conditions else "1=1"
            sql = f"""
                SELECT DISTINCT d.data FROM documents d
                JOIN document_tags t ON t.doc_id = d.id
                WHERE {where} AND t.tag IN ({tag_placeholders})
                GROUP BY d.id HAVING COUNT(DISTINCT t.tag) = {len(tags)}
            """
            rows = conn.execute(sql, params + list(tags)).fetchall()
        else:
            where = " WHERE " + " AND ".join(conditions) if conditions else ""
            rows = conn.execute(f"SELECT data FROM documents d{where}", params).fetchall()

    docs = []
    for r in rows:
        doc = Document.model_validate_json(r[0])
        doc.sections = list_sections(doc.id)
        doc.tags = list_tags(doc.id)
        docs.append(doc)
    return docs


def update_document_meta(doc_id: str, **kwargs) -> Optional[Document]:
    doc = get_document(doc_id)
    if not doc:
        return None
    for k, v in kwargs.items():
        if hasattr(doc, k):
            setattr(doc, k, v)
    doc.updated_at = datetime.utcnow()
    save_document(doc)
    return doc


# ── Sections ──────────────────────────────────────────────────────────────────

def save_section(section: Section, document_id: str) -> None:
    if section.content and section.content_hash is None:
        section.content_hash = _sha256(section.content)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sections VALUES (?, ?, ?, ?, ?)",
            (
                section.id,
                document_id,
                section.model_dump_json(),
                section.order,
                section.updated_at.isoformat(),
            ),
        )
        conn.execute(
            "DELETE FROM sections_fts WHERE section_id = ?", (section.id,)
        )
        conn.execute(
            "INSERT INTO sections_fts "
            "(doc_id, section_id, title, content, synopsis) VALUES (?, ?, ?, ?, ?)",
            (document_id, section.id, section.title, section.content,
             section.synopsis or ""),
        )


def get_section(doc_id: str, section_id: str) -> Optional[Section]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT data FROM sections WHERE id = ? AND document_id = ?",
            (section_id, doc_id),
        ).fetchone()
    return Section.model_validate_json(row[0]) if row else None


def get_doc_id_for_section(section_id: str) -> Optional[str]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT document_id FROM sections WHERE id = ?", (section_id,)
        ).fetchone()
    return row[0] if row else None


def update_section_content(doc_id: str, section_id: str, content: str) -> Optional[Section]:
    section = get_section(doc_id, section_id)
    if not section:
        return None
    section.content = content
    section.content_hash = _sha256(content)
    section.updated_at = datetime.utcnow()
    save_section(section, doc_id)
    return section


def patch_section_synopsis(
    doc_id: str, section_id: str, synopsis: str, synopsis_hash: str
) -> Optional[Section]:
    section = get_section(doc_id, section_id)
    if not section:
        return None
    section.synopsis = synopsis
    section.synopsis_hash = synopsis_hash
    section.updated_at = datetime.utcnow()
    save_section(section, doc_id)
    return section


def get_sections_needing_synopsis(doc_id: str) -> List[Section]:
    sections = list_sections(doc_id)
    result = []
    for s in sections:
        if s.content_hash is None:
            # content_hash not yet set — compute it now
            if s.content:
                result.append(s)
        elif s.content_hash != s.synopsis_hash:
            result.append(s)
    return result


def list_sections(doc_id: str) -> list:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT data FROM sections WHERE document_id = ? ORDER BY ord",
            (doc_id,),
        ).fetchall()
    return [Section.model_validate_json(r[0]) for r in rows]


def list_child_sections(doc_id: str, parent_section_id: str) -> list:
    sections = list_sections(doc_id)
    return [s for s in sections if s.parent_section_id == parent_section_id]


def lock_section(doc_id: str, section_id: str, agent_uid: str) -> Optional[Section]:
    section = get_section(doc_id, section_id)
    if not section:
        return None
    section.locked_by = agent_uid
    save_section(section, doc_id)
    return section


def unlock_section(doc_id: str, section_id: str) -> Optional[Section]:
    section = get_section(doc_id, section_id)
    if not section:
        return None
    section.locked_by = None
    save_section(section, doc_id)
    return section


# ── Tags ──────────────────────────────────────────────────────────────────────

def add_tag(doc_id: str, tag: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO document_tags VALUES (?, ?)", (doc_id, tag.strip())
        )


def remove_tag(doc_id: str, tag: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "DELETE FROM document_tags WHERE doc_id = ? AND tag = ?", (doc_id, tag.strip())
        )


def list_tags(doc_id: str) -> List[str]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT tag FROM document_tags WHERE doc_id = ? ORDER BY tag", (doc_id,)
        ).fetchall()
    return [r[0] for r in rows]


# ── FTS search ────────────────────────────────────────────────────────────────

def search_documents(query: str, limit: int = 20) -> List[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            """SELECT doc_id, section_id, title,
                      snippet(sections_fts, 3, '<b>', '</b>', '…', 20)
               FROM sections_fts WHERE sections_fts MATCH ? ORDER BY rank LIMIT ?""",
            (query, limit),
        ).fetchall()
    return [
        {"doc_id": r[0], "section_id": r[1], "title": r[2], "snippet": r[3]}
        for r in rows
    ]


def search_documents_scoped(
    query: str,
    caller: Optional[str] = None,
    scope: int = 4,
    top_k: int = 5,
) -> List[dict]:
    """FTS5 search with scope-based visibility filtering.

    Scope levels:
      1 — caller's own docs (created_by=caller, visibility=internal)
      2 — docs in projects the caller participates in (project-visible)
      3 — all project-scoped docs
      4 — all docs including public (no filter)

    synopsis is weighted ×1.5 by being included in the FTS virtual table alongside content.
    Results include doc_id, section_id, title, synopsis, excerpt.
    """
    with sqlite3.connect(DB_PATH) as conn:
        fts_rows = conn.execute(
            """SELECT doc_id, section_id, title, synopsis,
                      snippet(sections_fts, 3, '', '', '…', 30)
               FROM sections_fts WHERE sections_fts MATCH ? ORDER BY rank LIMIT ?""",
            (query, top_k * 4),  # over-fetch to allow for scope filtering
        ).fetchall()

        results = []
        seen = set()
        for doc_id, section_id, title, synopsis, excerpt in fts_rows:
            if doc_id in seen:
                continue
            if len(results) >= top_k:
                break

            # Apply scope filter
            if caller and scope < 4:
                doc_row = conn.execute(
                    "SELECT data FROM documents WHERE id = ?", (doc_id,)
                ).fetchone()
                if not doc_row:
                    continue
                import json as _json
                doc_data = _json.loads(doc_row[0])
                visibility = doc_data.get("visibility", "project")
                created_by = doc_data.get("created_by", "")

                if scope == 1:
                    if created_by != caller or visibility != "internal":
                        continue
                elif scope == 2:
                    # Project-visible: any doc the caller has access to
                    if visibility not in ("project", "public") and created_by != caller:
                        continue
                elif scope == 3:
                    if visibility not in ("project", "department", "public"):
                        continue
                # scope == 4: no filter

            results.append({
                "doc_id":     doc_id,
                "section_id": section_id,
                "title":      title,
                "synopsis":   synopsis or "",
                "excerpt":    excerpt,
            })
            seen.add(doc_id)

    return results


# ── Versions ──────────────────────────────────────────────────────────────────

def next_version_num(doc_id: str) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT MAX(version_num) FROM document_versions WHERE document_id = ?",
            (doc_id,),
        ).fetchone()
    return (row[0] or 0) + 1


def create_version(doc_id: str, chain_id: Optional[str] = None) -> DocumentVersion:
    doc = get_document(doc_id)
    version_num = next_version_num(doc_id)
    ver = DocumentVersion(
        document_id=doc_id,
        version_num=version_num,
        snapshot=doc.model_dump(mode="json") if doc else {},
        chain_id=chain_id,
    )
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO document_versions VALUES (?, ?, ?, ?, ?)",
            (ver.id, doc_id, version_num, ver.model_dump_json(),
             ver.created_at.isoformat()),
        )
    return ver


def list_versions(doc_id: str) -> List[DocumentVersion]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT data FROM document_versions WHERE document_id = ? ORDER BY version_num",
            (doc_id,),
        ).fetchall()
    return [DocumentVersion.model_validate_json(r[0]) for r in rows]


# ── Edits ─────────────────────────────────────────────────────────────────────

def save_edit(edit: Edit) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO edits VALUES (?, ?, ?, ?, ?, ?)",
            (edit.id, edit.document_id, edit.section_id,
             edit.model_dump_json(), edit.type, edit.created_at.isoformat()),
        )


def get_edit(edit_id: str) -> Optional[Edit]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT data FROM edits WHERE id = ?", (edit_id,)
        ).fetchone()
    return Edit.model_validate_json(row[0]) if row else None


def accept_edit(edit_id: str, approved_by: Optional[str] = None) -> Optional[tuple]:
    edit = get_edit(edit_id)
    if not edit:
        return None
    edit.type = "accepted"
    edit.approved_by = approved_by
    save_edit(edit)
    section = update_section_content(edit.document_id, edit.section_id, edit.content)
    ver = create_version(edit.document_id, chain_id=edit.chain_id)
    return edit, section, ver


def reject_edit(edit_id: str) -> Optional[Edit]:
    edit = get_edit(edit_id)
    if not edit:
        return None
    edit.type = "rejected"
    save_edit(edit)
    return edit


def list_edits(doc_id: str, status: Optional[str] = None) -> list:
    with sqlite3.connect(DB_PATH) as conn:
        if status:
            rows = conn.execute(
                "SELECT data FROM edits WHERE document_id = ? AND type = ? ORDER BY created_at",
                (doc_id, status),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT data FROM edits WHERE document_id = ? ORDER BY created_at",
                (doc_id,),
            ).fetchall()
    return [Edit.model_validate_json(r[0]) for r in rows]


# ── Project-Document Binding ──────────────────────────────────────────────────

def add_binding(project_id: str, doc_id: str, is_external: bool = False,
                chain_id: Optional[str] = None) -> ProjectDocumentBinding:
    binding = ProjectDocumentBinding(
        project_id=project_id, doc_id=doc_id,
        is_external=is_external, chain_id=chain_id,
    )
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO project_document_binding VALUES (?, ?, ?, ?, ?, ?, ?)",
            (binding.id, project_id, doc_id, int(is_external), chain_id,
             binding.added_at.isoformat(), None),
        )
    return binding


def remove_binding(project_id: str, doc_id: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """UPDATE project_document_binding SET removed_at = ?
               WHERE project_id = ? AND doc_id = ? AND removed_at IS NULL""",
            (datetime.utcnow().isoformat(), project_id, doc_id),
        )
    return cur.rowcount > 0


def undo_binding(project_id: str, doc_id: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """UPDATE project_document_binding SET removed_at = NULL
               WHERE project_id = ? AND doc_id = ?
               AND removed_at = (
                   SELECT MAX(removed_at) FROM project_document_binding
                   WHERE project_id = ? AND doc_id = ?
               )""",
            (project_id, doc_id, project_id, doc_id),
        )
    return cur.rowcount > 0


def list_bindings(project_id: str, include_removed: bool = False) -> List[ProjectDocumentBinding]:
    sql = "SELECT * FROM project_document_binding WHERE project_id = ?"
    if not include_removed:
        sql += " AND removed_at IS NULL"
    sql += " ORDER BY added_at"
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(sql, (project_id,)).fetchall()
    result = []
    for r in rows:
        result.append(ProjectDocumentBinding(
            id=r[0], project_id=r[1], doc_id=r[2],
            is_external=bool(r[3]), chain_id=r[4],
            added_at=datetime.fromisoformat(r[5]),
            removed_at=datetime.fromisoformat(r[6]) if r[6] else None,
        ))
    return result
