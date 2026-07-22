# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""WA-U-01..04 + AE-1-01..06: WriterAgent unit tests and post-write event tests."""
import sys
from pathlib import Path

import pytest
from unittest.mock import patch

_WRITER_DIR = Path(__file__).parent.parent.parent / "agents" / "writer"


def _import_writer_agent():
    """Import agents/writer/agent.py, which does `from llm import generate_section`
    expecting its own local llm.py. tests/llm/ is also a package named `llm`
    (real-LLM test suite, gated by @pytest.mark.llm) — pytest's import-mode
    package detection inserts tests/ into sys.path once tests/llm/ is collected
    anywhere in the session, which then shadows agents/writer/llm.py. Evict the
    cached entry and re-pin agents/writer at sys.path[0] before importing."""
    sys.modules.pop("llm", None)
    if sys.path[0] != str(_WRITER_DIR):
        sys.path.insert(0, str(_WRITER_DIR))
    import agent as writer_agent
    return writer_agent


def make_write_section_msg(chain_id="chain-wa", return_to="chatGateway",
                           doc_id="doc-001", section_name="Introduction"):
    return {
        "envelope": {
            "chainId": chain_id,
            "messageId": "msg-wa-001",
            "routing": {
                "returnTo": return_to,
                "route": ["humanGate"],   # humanGate is next in route
            },
            "lifecycle": {"ttlSeconds": 600},
        },
        "payload": {
            "type": "task.write_section",
            "doc_id": doc_id,
            "section_name": section_name,
        },
    }


# ── WA-U-01..03 ───────────────────────────────────────────────────────────────

def test_wa_u01_publishes_section_draft(mock_loop):
    writer_agent = _import_writer_agent()

    msg = make_write_section_msg()
    with patch("agent.generate_section", return_value="Generated text about temperature."):
        writer_agent.on_write_section(msg, mock_loop)

    drafts = mock_loop.of_type("result.section_draft")
    assert len(drafts) == 1
    assert drafts[0]["payload"]["content"] == "Generated text about temperature."


def test_wa_u02_proposal_inherits_chain_id(mock_loop):
    writer_agent = _import_writer_agent()

    msg = make_write_section_msg(chain_id="chain-inherit")
    with patch("agent.generate_section", return_value="text"):
        writer_agent.on_write_section(msg, mock_loop)

    assert mock_loop.last()["envelope"]["chainId"] == "chain-inherit"


def test_wa_u03_proposal_contains_doc_id_and_section_name(mock_loop):
    writer_agent = _import_writer_agent()

    msg = make_write_section_msg(doc_id="doc-xyz", section_name="Methods")
    with patch("agent.generate_section", return_value="methods text"):
        writer_agent.on_write_section(msg, mock_loop)

    payload = mock_loop.last()["payload"]
    assert payload["doc_id"] == "doc-xyz"
    assert payload["section_name"] == "Methods"


# ── WA-U-04 ──────────────────────────────────────────────────────────────────

def test_wa_u04_llm_error_publishes_skill_blocked(mock_loop):
    writer_agent = _import_writer_agent()

    msg = make_write_section_msg(return_to="chatGateway")
    with patch("agent.generate_section", side_effect=RuntimeError("LLM unavailable")):
        writer_agent.on_write_section(msg, mock_loop)

    blocked = mock_loop.of_type("system.skill_blocked")
    assert len(blocked) == 1
    assert blocked[0]["payload"]["skill"] == "write_section"
    assert "LLM unavailable" in blocked[0]["payload"]["reason"]
    assert "chatGateway" in blocked[0]["envelope"]["routing"]["targetAgentUids"]
    # no draft published
    assert mock_loop.of_type("result.section_draft") == []


# ── AE-1-01..06: post-write audit events (via Human Gate approve/reject) ──────

def make_parked_draft(pending_db, chain_id="chain-ae"):
    import pending as _pending
    msg = {
        "envelope": {
            "chainId": chain_id,
            "messageId": "msg-ae",
            "routing": {"returnTo": "chatGateway"},
        },
        "payload": {
            "type": "result.section_draft",
            "doc_id": "doc-ae",
            "section_name": "Results",
            "content": "Some results text.",
        },
    }
    return _pending.park(msg), chain_id


def test_ae_1_03_approve_publishes_edit_accepted(pending_db, mock_loop):
    import hg_agent
    from unittest.mock import MagicMock, patch

    pid, chain_id = make_parked_draft(pending_db)
    mock_section = {"id": "sec-ae", "title": "Results", "content": "Some results text.", "order": 1}
    mock_doc = {"id": "doc-ae", "sections": []}

    mock_http = MagicMock()
    mock_http.__enter__ = lambda s: s
    mock_http.__exit__ = MagicMock(return_value=False)
    mock_http.get.return_value = MagicMock(status_code=200, json=lambda: mock_doc)
    mock_http.post.return_value = MagicMock(status_code=201, json=lambda: mock_section)

    with patch("hg_agent.httpx.Client", return_value=mock_http):
        hg_agent.on_approve(
            {"envelope": {"chainId": "chain-approve-ae", "messageId": "m", "routing": {}},
             "payload": {"type": "system.approval_granted", "proposal_id": pid}},
            mock_loop,
        )

    accepted = mock_loop.of_type("event.edit_accepted")
    assert len(accepted) == 1
    assert accepted[0]["payload"]["proposal_id"] == pid


def test_ae_1_01_02_approve_publishes_section_written_with_metadata(pending_db, mock_loop):
    import hg_agent
    from unittest.mock import MagicMock, patch

    pid, chain_id = make_parked_draft(pending_db, chain_id="chain-meta")
    mock_section = {"id": "sec-meta-001", "title": "Results", "content": "text", "order": 1}
    mock_doc = {"id": "doc-ae", "sections": []}

    mock_http = MagicMock()
    mock_http.__enter__ = lambda s: s
    mock_http.__exit__ = MagicMock(return_value=False)
    mock_http.get.return_value = MagicMock(status_code=200, json=lambda: mock_doc)
    mock_http.post.return_value = MagicMock(status_code=201, json=lambda: mock_section)

    with patch("hg_agent.httpx.Client", return_value=mock_http):
        hg_agent.on_approve(
            {"envelope": {"chainId": "chain-approve-meta", "messageId": "m", "routing": {}},
             "payload": {"type": "system.approval_granted", "proposal_id": pid}},
            mock_loop,
        )

    written = mock_loop.of_type("event.section_written")
    assert len(written) == 1
    # AE-1-02: entity_id and service
    assert written[0]["payload"]["entity_id"] == "sec-meta-001"
    assert written[0]["payload"]["service"] == "document_service"


def test_ae_1_04_reject_publishes_edit_rejected(pending_db, mock_loop):
    import pending as _pending
    import hg_agent

    pid, chain_id = make_parked_draft(pending_db, chain_id="chain-rej-ae")
    hg_agent.on_reject(
        {"envelope": {"chainId": "chain-reject-ae", "messageId": "m", "routing": {}},
         "payload": {"type": "system.approval_rejected", "proposal_id": pid, "comment": ""}},
        mock_loop,
    )

    rejected = mock_loop.of_type("event.edit_rejected")
    assert len(rejected) == 1


def test_ae_1_05_audit_events_have_no_route_or_return_to(pending_db, mock_loop):
    import hg_agent
    from unittest.mock import MagicMock, patch

    pid, _ = make_parked_draft(pending_db)
    mock_section = {"id": "sec-no-route", "title": "Results", "content": "x", "order": 1}
    mock_doc = {"id": "doc-ae", "sections": []}

    mock_http = MagicMock()
    mock_http.__enter__ = lambda s: s
    mock_http.__exit__ = MagicMock(return_value=False)
    mock_http.get.return_value = MagicMock(status_code=200, json=lambda: mock_doc)
    mock_http.post.return_value = MagicMock(status_code=201, json=lambda: mock_section)

    with patch("hg_agent.httpx.Client", return_value=mock_http):
        hg_agent.on_approve(
            {"envelope": {"chainId": "chain-no-route", "messageId": "m", "routing": {}},
             "payload": {"type": "system.approval_granted", "proposal_id": pid}},
            mock_loop,
        )

    for event_type in ("event.section_written", "event.edit_accepted"):
        events = mock_loop.of_type(event_type)
        for ev in events:
            assert ev["envelope"]["routing"]["route"] == []
            assert ev["envelope"]["routing"]["returnTo"] is None


def test_ae_1_06_audit_event_chain_id_matches_original(pending_db, mock_loop):
    import hg_agent
    from unittest.mock import MagicMock, patch

    original_chain = "chain-original-run"
    pid, _ = make_parked_draft(pending_db, chain_id=original_chain)
    mock_section = {"id": "sec-chain", "title": "Results", "content": "x", "order": 1}
    mock_doc = {"id": "doc-ae", "sections": []}

    mock_http = MagicMock()
    mock_http.__enter__ = lambda s: s
    mock_http.__exit__ = MagicMock(return_value=False)
    mock_http.get.return_value = MagicMock(status_code=200, json=lambda: mock_doc)
    mock_http.post.return_value = MagicMock(status_code=201, json=lambda: mock_section)

    with patch("hg_agent.httpx.Client", return_value=mock_http):
        hg_agent.on_approve(
            {"envelope": {"chainId": "chain-approval-cmd", "messageId": "m", "routing": {}},
             "payload": {"type": "system.approval_granted", "proposal_id": pid}},
            mock_loop,
        )

    for event_type in ("event.section_written", "event.edit_accepted"):
        for ev in mock_loop.of_type(event_type):
            # chain_id comes from the PARKED message (original /run chain), not the /approve chain
            assert ev["envelope"]["chainId"] == original_chain
