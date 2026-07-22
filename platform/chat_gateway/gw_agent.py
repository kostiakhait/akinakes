# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from agent_lib import AgentBusClient, AgentLoop
from agent_lib.builders import make_agent

BUS_URL = os.getenv("BUS_URL", "http://localhost:8000")
AGENT_UID = "chatGateway"

client = AgentBusClient(BUS_URL)
agent = make_agent(AGENT_UID, role="gateway", description="chat gateway result receiver")
loop = AgentLoop(client, agent, long_poll_seconds=5)

# proposal_id → display info (populated by on_approval_request)
_pending: dict = {}


@loop.on("system.approval_request")
def on_approval_request(msg, loop):
    p = msg["payload"]
    pid = p["proposal_id"]
    _pending[pid] = p
    preview = p.get("preview", "")[:120].replace("\n", " ")
    print(f"\n  [Proposal {pid}] section '{p.get('section_name')}' in doc {p.get('doc_id')}")
    print(f"  Preview: {preview}...")
    print(f"  → /approve {pid}  |  /reject {pid} [reason]")
    print("> ", end="", flush=True)


@loop.on("result.section_saved")
def on_section_saved(msg, loop):
    p = msg["payload"]
    _pending.pop(p.get("proposal_id"), None)
    print(f"\n  ✓ Section '{p.get('section_name')}' saved to {p.get('doc_id')}.")
    print("> ", end="", flush=True)


@loop.on("result.section_rejected")
def on_section_rejected(msg, loop):
    p = msg["payload"]
    _pending.pop(p.get("proposal_id"), None)
    print(f"\n  ✗ Proposal {p.get('proposal_id')} rejected.")
    print("> ", end="", flush=True)


@loop.on("result.plan_saved")
def on_plan_saved(msg, loop):
    p = msg["payload"]
    print(f"\n  ✓ Experiment plan saved: {p.get('plan_id')}")
    print(f"  Objective: {p.get('objective', '')[:80]}")
    print(f"  → /runexp {p.get('plan_id')}")
    print("> ", end="", flush=True)


@loop.on("result.plan_rejected")
def on_plan_rejected(msg, loop):
    p = msg["payload"]
    print(f"\n  ✗ Experiment plan rejected. Comment: {p.get('comment', '')}")
    print("> ", end="", flush=True)


@loop.on("result.coordinator_progress")
def on_coordinator_progress(msg, loop):
    p = msg["payload"]
    print(f"\n  [CoordinatorAgent] {p.get('route_summary', '')}")
    if p.get("sections"):
        print(f"  Sections: {', '.join(p['sections'])}")
    print("> ", end="", flush=True)


@loop.on("result.sections_saved")
def on_sections_saved(msg, loop):
    p = msg["payload"]
    print(f"\n  ✓ {p.get('sections_saved', '?')} sections saved to {p.get('doc_id')}.")
    print("> ", end="", flush=True)


def start_listener():
    loop.run()
