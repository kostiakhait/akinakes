# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Acceptance test: full document loop end-to-end.

Requires full stack:
  - Agent Bus on :8000
  - Document Service on :8001
  - Human Gate agent running
  - WriterAgent running

Run with: pytest -m acceptance
"""
import time
import uuid
import pytest

pytestmark = pytest.mark.acceptance


def services_available():
    try:
        import httpx
        bus = httpx.get("http://localhost:8000/health", timeout=2)
        ds = httpx.get("http://localhost:8001/docs", timeout=2)
        return bus.status_code == 200 and ds.status_code == 200
    except Exception:
        return False


@pytest.fixture(autouse=True)
def require_stack():
    if not services_available():
        pytest.skip("Full stack not running (bus :8000, document service :8001)")


def test_phase1_document_loop():
    """
    Full: /newdoc → /run write_section → Human Gate parks → /approve →
    document has section content.
    """
    import httpx
    from agent_lib import AgentBusClient
    from agent_lib.builders import make_agent, make_message

    DS_URL = "http://localhost:8001"
    BUS_URL = "http://localhost:8000"

    c = AgentBusClient(BUS_URL)
    gw = make_agent("chatGateway_test", role="gateway")

    # Step 1: create document
    resp = httpx.post(f"{DS_URL}/documents", json={"type": "article", "title": "Test Paper"})
    assert resp.status_code == 201
    doc_id = resp.json()["id"]

    # Step 2: publish task.write_section
    chain_id = str(uuid.uuid4())
    msg = make_message(
        sender_uid="chatGateway_test",
        payload_type="task.write_section",
        chain_id=chain_id,
        route=["writerAgent", "humanGate"],
        return_to="chatGateway_test",
        ttl_seconds=120,
        doc_id=doc_id,
        section_name="Introduction",
    )
    c.publish(msg)

    # Step 3: wait for Human Gate to park and send approval_request back
    proposal_id = None
    for _ in range(20):
        result = c.poll(gw, limit=5, wait_seconds=2)
        for delivery in result.get("messages", []):
            m = delivery["message"]
            if (m["envelope"]["chainId"] == chain_id and
                    m["payload"]["type"] == "system.approval_request"):
                proposal_id = m["payload"]["proposal_id"]
                break
        if proposal_id:
            break

    assert proposal_id is not None, "Human Gate did not send approval_request"

    # Step 4: approve
    c.publish(make_message(
        sender_uid="chatGateway_test",
        payload_type="system.approval_granted",
        chain_id=str(uuid.uuid4()),
        target_agent_uids=["humanGate"],
        ttl_seconds=60,
        proposal_id=proposal_id,
    ))

    # Step 5: wait for result.section_saved
    section_saved = False
    for _ in range(20):
        result = c.poll(gw, limit=5, wait_seconds=2)
        for delivery in result.get("messages", []):
            m = delivery["message"]
            if (m["envelope"]["chainId"] == chain_id and
                    m["payload"]["type"] == "result.section_saved"):
                section_saved = True
                break
        if section_saved:
            break

    assert section_saved, "result.section_saved not received"

    # Step 6: verify document has non-empty Introduction section
    doc = httpx.get(f"{DS_URL}/documents/{doc_id}").json()
    intro = next((s for s in doc["sections"] if s["title"] == "Introduction"), None)
    assert intro is not None, "Introduction section not found"
    assert intro["content"] != "", "Introduction section content is empty"
