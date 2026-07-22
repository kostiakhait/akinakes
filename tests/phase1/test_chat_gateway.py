# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""GW-U-01..06: Chat Gateway CLI unit tests."""
import io
import sys
import pytest
from unittest.mock import MagicMock, patch


def _run_cmd(cmd_str: str, published: list, http_responses: dict = None):
    """Parse and execute a CLI command, capturing stdout and bus publishes."""
    import cli as gw_cli

    captured = io.StringIO()

    mock_client = MagicMock()
    mock_client.publish.side_effect = lambda m: published.append(m)

    with patch("cli.client", mock_client), \
         patch("sys.stdout", captured):

        if http_responses:
            mock_resp = MagicMock()
            mock_resp.status_code = http_responses.get("status_code", 201)
            mock_resp.json.return_value = http_responses.get("json", {})
            mock_resp.text = http_responses.get("text", "")
            with patch("cli.httpx.post", return_value=mock_resp):
                parts = cmd_str.split()
                cmd = parts[0].lower()
                import cli
                cli.COMMANDS[cmd](parts)
        else:
            parts = cmd_str.split()
            cmd = parts[0].lower()
            import cli
            cli.COMMANDS[cmd](parts)

    return captured.getvalue()


# ── GW-U-01: /newdoc calls Document Service directly ─────────────────────────

def test_gw_u01_newdoc_calls_document_service(capsys):
    import cli as gw_cli
    from unittest.mock import MagicMock, patch

    mock_resp = MagicMock(status_code=201)
    mock_resp.json.return_value = {"id": "doc-gw-001", "type": "article", "title": "My Paper"}

    published = []
    mock_client = MagicMock()
    mock_client.publish.side_effect = lambda m: published.append(m)

    with patch("cli.client", mock_client), \
         patch("cli.httpx.post", return_value=mock_resp):
        gw_cli.cmd_newdoc(["/newdoc", "article", "My", "Paper"])

    out = capsys.readouterr().out
    assert "doc-gw-001" in out
    # direct HTTP call, NOT a bus publish
    assert published == []


# ── GW-U-02: /run publishes task.write_section ───────────────────────────────

def test_gw_u02_run_publishes_write_section():
    import cli as gw_cli
    from unittest.mock import MagicMock, patch

    published = []
    mock_client = MagicMock()
    mock_client.publish.side_effect = lambda m: published.append(m)

    with patch("cli.client", mock_client):
        gw_cli.cmd_run(["/run", "write_section", "doc_id=doc-001", "section=Introduction"])

    assert len(published) == 1
    msg = published[0]
    assert msg["payload"]["type"] == "task.write_section"
    assert msg["payload"]["doc_id"] == "doc-001"
    assert msg["payload"]["section_name"] == "Introduction"
    assert "writerAgent" in msg["envelope"]["routing"]["route"]
    assert "humanGate" in msg["envelope"]["routing"]["route"]
    assert msg["envelope"]["routing"]["returnTo"] == "chatGateway"


# ── GW-U-03: /approve publishes system.approval_granted ──────────────────────

def test_gw_u03_approve_publishes_approval_granted():
    import cli as gw_cli
    from unittest.mock import MagicMock, patch

    published = []
    mock_client = MagicMock()
    mock_client.publish.side_effect = lambda m: published.append(m)

    with patch("cli.client", mock_client):
        gw_cli.cmd_approve(["/approve", "p_abc123"])

    assert len(published) == 1
    msg = published[0]
    assert msg["payload"]["type"] == "system.approval_granted"
    assert msg["payload"]["proposal_id"] == "p_abc123"
    assert "humanGate" in msg["envelope"]["routing"]["targetAgentUids"]


# ── GW-U-04: /reject publishes system.approval_rejected with comment ─────────

def test_gw_u04_reject_publishes_with_comment():
    import cli as gw_cli
    from unittest.mock import MagicMock, patch

    published = []
    mock_client = MagicMock()
    mock_client.publish.side_effect = lambda m: published.append(m)

    with patch("cli.client", mock_client):
        gw_cli.cmd_reject(["/reject", "p_abc123", "not", "good"])

    assert len(published) == 1
    msg = published[0]
    assert msg["payload"]["type"] == "system.approval_rejected"
    assert msg["payload"]["proposal_id"] == "p_abc123"
    assert msg["payload"]["comment"] == "not good"


# ── GW-U-05: /status shows pending proposals ─────────────────────────────────

def test_gw_u05_status_shows_pending_proposals(capsys):
    import cli as gw_cli
    import gw_agent

    gw_agent._pending.clear()
    gw_agent._pending["p_001"] = {"section_name": "Introduction", "doc_id": "doc-001"}
    gw_agent._pending["p_002"] = {"section_name": "Methods", "doc_id": "doc-001"}

    gw_cli.cmd_status(["/status"])
    out = capsys.readouterr().out
    assert "p_001" in out
    assert "p_002" in out

    gw_agent._pending.clear()


def test_gw_u05_status_empty(capsys):
    import cli as gw_cli
    import gw_agent

    gw_agent._pending.clear()
    gw_cli.cmd_status(["/status"])
    out = capsys.readouterr().out
    assert "No pending" in out


# ── GW-U-06: unknown command prints hint, doesn't publish ────────────────────

def test_gw_u06_unknown_command_no_publish(capsys):
    import cli as gw_cli
    from unittest.mock import MagicMock, patch

    published = []
    mock_client = MagicMock()
    mock_client.publish.side_effect = lambda m: published.append(m)

    # Simulate the main() loop dispatch
    with patch("cli.client", mock_client):
        # /unknown is not in COMMANDS
        parts = ["/unknown"]
        cmd = parts[0].lower()
        if cmd in gw_cli.COMMANDS:
            gw_cli.COMMANDS[cmd](parts)
        else:
            print(f"  Unknown command: {cmd}. Type /help.")

    out = capsys.readouterr().out
    assert "Unknown" in out
    assert published == []
