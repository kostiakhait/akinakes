# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""HG-U-01..08: Human Gate unit tests."""
import json
import time
import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch


# ── helpers ──────────────────────────────────────────────────────────────────

def make_draft_msg(chain_id="chain-001", return_to="chatGateway",
                   doc_id="doc-001", section_name="Introduction",
                   content="Draft text."):
    return {
        "envelope": {
            "chainId": chain_id,
            "messageId": "msg-001",
            "routing": {"returnTo": return_to},
        },
        "payload": {
            "type": "result.section_draft",
            "doc_id": doc_id,
            "section_name": section_name,
            "content": content,
        },
    }


def make_approval_msg(proposal_id, chain_id="chain-002"):
    return {
        "envelope": {"chainId": chain_id, "messageId": "msg-002", "routing": {}},
        "payload": {"type": "system.approval_granted", "proposal_id": proposal_id},
    }


def make_rejection_msg(proposal_id, comment="", chain_id="chain-003"):
    return {
        "envelope": {"chainId": chain_id, "messageId": "msg-003", "routing": {}},
        "payload": {"type": "system.approval_rejected",
                    "proposal_id": proposal_id, "comment": comment},
    }


# ── HG-U-02, 03: pending storage ─────────────────────────────────────────────

def test_hg_u02_parked_message_persists_in_sqlite(pending_db):
    msg = make_draft_msg()
    pid = pending_db.park(msg)
    fetched = pending_db.get(pid)
    assert fetched is not None
    assert fetched["payload"]["doc_id"] == "doc-001"


def test_hg_u03_parked_message_survives_restart(tmp_path, monkeypatch):
    import pending
    monkeypatch.setattr(pending, "DB_PATH", tmp_path / "hg.db")
    pending.init_db()

    msg = make_draft_msg(doc_id="doc-persist")
    pid = pending.park(msg)

    # Simulate restart: create a fresh pending module reference (same DB_PATH)
    pending.init_db()  # idempotent, same file
    fetched = pending.get(pid)
    assert fetched is not None
    assert fetched["payload"]["doc_id"] == "doc-persist"


# ── HG-U-07: timeout / expire ────────────────────────────────────────────────

def test_hg_u07_expired_message_removed_by_expire_old(tmp_path, monkeypatch):
    import pending
    monkeypatch.setattr(pending, "DB_PATH", tmp_path / "hg_expire.db")
    pending.init_db()

    msg = make_draft_msg()
    pid = pending.park(msg, timeout=1)  # 1 second TTL

    # Force expiry by directly updating the DB
    import sqlite3
    past = (datetime.utcnow() - timedelta(seconds=10)).isoformat()
    with sqlite3.connect(tmp_path / "hg_expire.db") as conn:
        conn.execute("UPDATE pending SET expires_at = ? WHERE proposal_id = ?", (past, pid))

    pending.expire_old()
    assert pending.get(pid) is None


# ── HG-U-01: on_draft parks and notifies ─────────────────────────────────────

def test_hg_u01_on_draft_parks_and_publishes_approval_request(pending_db, mock_loop):
    import pending as _pending
    import hg_agent

    msg = make_draft_msg(chain_id="chain-test")

    hg_agent.on_draft(msg, mock_loop)

    # message was parked
    active = _pending.list_active()
    assert len(active) == 1
    pid = active[0]["proposal_id"]

    # approval_request was published
    reqs = mock_loop.of_type("system.approval_request")
    assert len(reqs) == 1
    assert reqs[0]["payload"]["proposal_id"] == pid
    assert reqs[0]["payload"]["doc_id"] == "doc-001"
    assert reqs[0]["payload"]["section_name"] == "Introduction"
    assert reqs[0]["envelope"]["chainId"] == "chain-test"


# ── HG-U-04: approve applies content and notifies ────────────────────────────

def test_hg_u04_approve_writes_to_document_service_and_notifies(pending_db, mock_loop, monkeypatch):
    import pending as _pending
    import hg_agent

    draft_msg = make_draft_msg(chain_id="chain-approve", return_to="chatGateway")
    pid = _pending.park(draft_msg)

    # Mock httpx.Client to avoid real HTTP calls
    mock_section = {"id": "sec-001", "title": "Introduction", "content": "Draft text.", "order": 1}
    mock_doc = {"id": "doc-001", "sections": []}

    mock_http = MagicMock()
    mock_http.__enter__ = lambda s: s
    mock_http.__exit__ = MagicMock(return_value=False)
    mock_http.get.return_value = MagicMock(status_code=200, json=lambda: mock_doc)
    mock_http.post.return_value = MagicMock(status_code=201, json=lambda: mock_section)

    with patch("hg_agent.httpx.Client", return_value=mock_http):
        approval_msg = make_approval_msg(pid)
        hg_agent.on_approve(approval_msg, mock_loop)

    # section was removed from pending
    assert _pending.get(pid) is None

    # result.section_saved was published to returnTo
    saved = mock_loop.of_type("result.section_saved")
    assert len(saved) == 1
    assert saved[0]["payload"]["doc_id"] == "doc-001"
    assert saved[0]["payload"]["section_name"] == "Introduction"
    assert "chatGateway" in saved[0]["envelope"]["routing"]["targetAgentUids"]


# ── HG-U-05, 06: reject ───────────────────────────────────────────────────────

def test_hg_u05_reject_removes_from_pending_and_notifies(pending_db, mock_loop):
    import pending as _pending
    import hg_agent

    draft_msg = make_draft_msg(chain_id="chain-reject", return_to="chatGateway")
    pid = _pending.park(draft_msg)

    rejection_msg = make_rejection_msg(pid)
    hg_agent.on_reject(rejection_msg, mock_loop)

    assert _pending.get(pid) is None
    rejected = mock_loop.of_type("result.section_rejected")
    assert len(rejected) == 1
    assert "chatGateway" in rejected[0]["envelope"]["routing"]["targetAgentUids"]


def test_hg_u06_reject_preserves_comment(pending_db, mock_loop):
    import pending as _pending
    import hg_agent

    draft_msg = make_draft_msg(chain_id="chain-comment", return_to="chatGateway")
    pid = _pending.park(draft_msg)

    rejection_msg = make_rejection_msg(pid, comment="needs more detail")
    hg_agent.on_reject(rejection_msg, mock_loop)

    rejected = mock_loop.of_type("result.section_rejected")
    assert rejected[0]["payload"]["comment"] == "needs more detail"


# ── HG-U-08 ───────────────────────────────────────────────────────────────────
# REQ-NF-SEC-03 enforcement (execution skill without HumanGate in route is
# rejected by the Bus) is a Bus-level feature, not yet implemented.
@pytest.mark.skip(reason="Bus-level enforcement of REQ-NF-SEC-03 not yet implemented")
def test_hg_u08_execution_skill_without_humangate_rejected():
    pass
