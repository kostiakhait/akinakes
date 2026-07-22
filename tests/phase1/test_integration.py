# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""P1-I-01..04: Integration tests — require running Agent Bus on localhost:8000."""
import time
import uuid
import pytest

pytestmark = pytest.mark.integration


def bus_available():
    try:
        import httpx
        r = httpx.get("http://localhost:8000/health", timeout=2)
        return r.status_code == 200
    except Exception:
        return False


@pytest.fixture(autouse=True)
def require_bus():
    if not bus_available():
        pytest.skip("Agent Bus not running on localhost:8000")


# ── P1-I-01: Bus accepts publish and poll from multiple agents ────────────────

def test_p1_i01_bus_accepts_concurrent_publish_and_poll():
    import threading
    from agent_lib import AgentBusClient
    from agent_lib.builders import make_agent, make_message

    results = []
    errors = []

    def agent_cycle(agent_id):
        try:
            c = AgentBusClient("http://localhost:8000")
            ag = make_agent(f"agent_{agent_id}", role="test_role")
            chain_id = str(uuid.uuid4())
            msg = make_message(
                sender_uid=f"agent_{agent_id}",
                payload_type="test.ping",
                chain_id=chain_id,
                target_agent_uids=[f"agent_{agent_id}"],
                ttl_seconds=30,
                index=agent_id,
            )
            c.publish(msg)
            poll_result = c.poll(ag, limit=5, wait_seconds=1)
            msgs = [
                d["message"] for d in poll_result.get("messages", [])
                if d["message"]["envelope"]["chainId"] == chain_id
            ]
            results.append(len(msgs) > 0)
        except Exception as e:
            errors.append(str(e))

    threads = [threading.Thread(target=agent_cycle, args=(i,)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert errors == [], f"Agent errors: {errors}"
    assert sum(results) >= 8, f"Only {sum(results)}/10 agents received their message"


# ── P1-I-02: WriterAgent receives message from bus (not direct call) ─────────

def test_p1_i02_writer_agent_receives_from_bus():
    from agent_lib import AgentBusClient
    from agent_lib.builders import make_agent, make_message

    c = AgentBusClient("http://localhost:8000")
    writer_agent = make_agent("writerAgent", role="writer",
                              specialization=["writing", "content_generation"])
    chain_id = str(uuid.uuid4())
    msg = make_message(
        sender_uid="test_gateway",
        payload_type="task.write_section",
        chain_id=chain_id,
        route=["writerAgent"],
        ttl_seconds=30,
        doc_id="doc-integration-01",
        section_name="Abstract",
    )
    c.publish(msg)

    # WriterAgent polls — simulate its poll
    result = c.poll(writer_agent, limit=5, wait_seconds=3)
    received = [
        d["message"] for d in result.get("messages", [])
        if d["message"]["envelope"]["chainId"] == chain_id
    ]
    assert len(received) >= 1, "WriterAgent did not receive the message from bus"
    assert received[0]["payload"]["type"] == "task.write_section"


# ── P1-I-03: Human Gate receives proposal from WriterAgent via bus ────────────

def test_p1_i03_human_gate_receives_draft_from_writer():
    from agent_lib import AgentBusClient
    from agent_lib.builders import make_agent, make_message

    c = AgentBusClient("http://localhost:8000")
    hg_agent = make_agent("humanGate", role="human_gate")
    chain_id = str(uuid.uuid4())

    # Simulate WriterAgent publishing a section_draft targeting humanGate
    draft = make_message(
        sender_uid="writerAgent",
        payload_type="result.section_draft",
        chain_id=chain_id,
        route=["humanGate"],
        ttl_seconds=30,
        doc_id="doc-integration-02",
        section_name="Introduction",
        content="Draft content.",
    )
    c.publish(draft)

    result = c.poll(hg_agent, limit=5, wait_seconds=3)
    received = [
        d["message"] for d in result.get("messages", [])
        if d["message"]["envelope"]["chainId"] == chain_id
    ]
    assert len(received) >= 1
    assert received[0]["payload"]["section_name"] == "Introduction"


# ── P1-I-04: Chat Gateway receives final result via returnTo ──────────────────

def test_p1_i04_chat_gateway_receives_result_via_return_to():
    from agent_lib import AgentBusClient
    from agent_lib.builders import make_agent, make_message

    c = AgentBusClient("http://localhost:8000")
    gw_agent = make_agent("chatGateway", role="gateway")
    chain_id = str(uuid.uuid4())

    # Simulate Human Gate publishing section_saved back to chatGateway
    result_msg = make_message(
        sender_uid="humanGate",
        payload_type="result.section_saved",
        chain_id=chain_id,
        target_agent_uids=["chatGateway"],
        ttl_seconds=30,
        doc_id="doc-integration-03",
        section_name="Introduction",
    )
    c.publish(result_msg)

    result = c.poll(gw_agent, limit=5, wait_seconds=3)
    received = [
        d["message"] for d in result.get("messages", [])
        if d["message"]["envelope"]["chainId"] == chain_id
    ]
    assert len(received) >= 1
    assert received[0]["payload"]["type"] == "result.section_saved"
