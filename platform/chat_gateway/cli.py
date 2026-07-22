# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import subprocess
import sys
import os

REQUIRED = [("httpx", "httpx")]
for import_name, pip_name in REQUIRED:
    try:
        __import__(import_name)
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import uuid
import threading
import httpx

from agent_lib.builders import make_message
from gw_agent import client, AGENT_UID, _pending, start_listener

DOCUMENT_SERVICE_URL = os.getenv("DOCUMENT_SERVICE_URL", "http://localhost:8001")
EXPERIMENT_SERVICE_URL = os.getenv("EXPERIMENT_SERVICE_URL", "http://localhost:8002")


def cmd_newdoc(parts: list):
    if len(parts) < 3:
        print("  Usage: /newdoc <type> <title> [sections=\"A,B,C\"]")
        return
    doc_type = parts[1]
    # Collect title tokens until we hit sections=
    title_parts = []
    sections_raw = None
    for token in parts[2:]:
        if token.lower().startswith("sections="):
            sections_raw = token.split("=", 1)[1].strip("\"'")
        else:
            title_parts.append(token)
    title = " ".join(title_parts).strip("\"'")
    body: dict = {"type": doc_type, "title": title}
    if sections_raw:
        body["section_titles"] = [s.strip() for s in sections_raw.split(",") if s.strip()]
    try:
        resp = httpx.post(f"{DOCUMENT_SERVICE_URL}/documents", json=body)
        if resp.status_code == 201:
            doc = resp.json()
            sec_count = len(doc.get("sections", []))
            suffix = f" ({sec_count} sections)" if sec_count else ""
            print(f"  ✓ Document created: {doc['id']}{suffix}")
        else:
            print(f"  ✗ Error {resp.status_code}: {resp.text}")
    except httpx.ConnectError:
        print("  ✗ Cannot connect to Document Service (is it running on port 8001?)")


def cmd_run(parts: list):
    skill = parts[1] if len(parts) > 1 else ""
    if skill == "write_section":
        _run_write_section(parts)
    elif skill == "generate_article":
        _run_generate_article(parts)
    else:
        print("  Usage: /run write_section|generate_article ...")


def _run_write_section(parts: list):
    kwargs = {}
    for token in parts[2:]:
        if "=" in token:
            k, v = token.split("=", 1)
            kwargs[k] = v
    doc_id = kwargs.get("doc_id")
    section_name = kwargs.get("section")
    if not doc_id or not section_name:
        print("  Usage: /run write_section doc_id=<id> section=<name>")
        return
    chain_id = str(uuid.uuid4())
    msg = make_message(
        sender_uid=AGENT_UID,
        payload_type="task.write_section",
        chain_id=chain_id,
        route=["writerAgent", "humanGate"],
        return_to=AGENT_UID,
        ttl_seconds=600,
        doc_id=doc_id,
        section_name=section_name,
    )
    client.publish(msg)
    print(f"  ⏳ Task published (chain {chain_id[:8]}…). Waiting for agent…")


def _run_generate_article(parts: list):
    kwargs = {}
    for token in parts[2:]:
        if "=" in token:
            k, v = token.split("=", 1)
            kwargs[k] = v.strip("\"'")
    doc_id = kwargs.get("doc_id")
    sections_raw = kwargs.get("sections", "")
    sections = [s.strip() for s in sections_raw.split(",") if s.strip()]
    if not doc_id or not sections:
        print("  Usage: /run generate_article doc_id=<id> sections=\"Intro,Methods,Results\"")
        return
    chain_id = str(uuid.uuid4())
    msg = make_message(
        sender_uid=AGENT_UID,
        payload_type="task.generate_article",
        chain_id=chain_id,
        route=["coordinatorAgent"],
        return_to=AGENT_UID,
        ttl_seconds=600,
        doc_id=doc_id,
        sections=sections,
    )
    client.publish(msg)
    print(f"  ⏳ Generating article (chain {chain_id[:8]}…). Waiting for CoordinatorAgent…")


def cmd_approve(parts: list):
    if len(parts) < 2:
        print("  Usage: /approve <proposal_id>")
        return
    proposal_id = parts[1]
    client.publish(make_message(
        sender_uid=AGENT_UID,
        payload_type="system.approval_granted",
        chain_id=str(uuid.uuid4()),
        target_agent_uids=["humanGate"],
        ttl_seconds=60,
        proposal_id=proposal_id,
    ))


def cmd_reject(parts: list):
    if len(parts) < 2:
        print("  Usage: /reject <proposal_id> [reason]")
        return
    proposal_id = parts[1]
    comment = " ".join(parts[2:]) if len(parts) > 2 else ""
    client.publish(make_message(
        sender_uid=AGENT_UID,
        payload_type="system.approval_rejected",
        chain_id=str(uuid.uuid4()),
        target_agent_uids=["humanGate"],
        ttl_seconds=60,
        proposal_id=proposal_id,
        comment=comment,
    ))


def cmd_status(_):
    if not _pending:
        print("  No pending proposals.")
    else:
        for pid, info in _pending.items():
            print(f"  • {pid}: section '{info.get('section_name')}' in {info.get('doc_id')}")


def cmd_newexp(parts: list):
    if len(parts) < 2:
        print("  Usage: /newexp <objective>")
        return
    objective = " ".join(parts[1:]).strip("\"'")
    chain_id = str(uuid.uuid4())
    msg = make_message(
        sender_uid=AGENT_UID,
        payload_type="task.create_experiment_plan",
        chain_id=chain_id,
        route=["plannerAgent", "humanGate"],
        return_to=AGENT_UID,
        ttl_seconds=600,
        objective=objective,
        title=objective[:60],
    )
    client.publish(msg)
    print(f"  ⏳ Planning experiment (chain {chain_id[:8]}…). Waiting for PlannerAgent…")


def cmd_runexp(parts: list):
    if len(parts) < 2:
        print("  Usage: /runexp <plan_id>")
        return
    plan_id = parts[1]
    try:
        resp = httpx.post(
            f"{EXPERIMENT_SERVICE_URL}/experiments/runs",
            json={"plan_id": plan_id},
        )
        if resp.status_code == 201:
            run = resp.json()
            httpx.patch(
                f"{EXPERIMENT_SERVICE_URL}/experiments/runs/{run['id']}/status",
                json={"status": "running"},
            )
            print(f"  ✓ Run created: {run['id']} (status: running)")
        else:
            print(f"  ✗ Error {resp.status_code}: {resp.text}")
    except httpx.ConnectError:
        print("  ✗ Cannot connect to Experiment Service (is it running on port 8002?)")


def cmd_result(parts: list):
    if len(parts) < 3:
        print("  Usage: /result <run_id> <result_text>")
        return
    run_id = parts[1]
    result_text = " ".join(parts[2:]).strip("\"'")
    try:
        resp = httpx.patch(
            f"{EXPERIMENT_SERVICE_URL}/experiments/runs/{run_id}/status",
            json={"status": "done", "result": result_text},
        )
        if resp.status_code == 200:
            print(f"  ✓ Run {run_id} marked done.")
        else:
            print(f"  ✗ Error {resp.status_code}: {resp.text}")
    except httpx.ConnectError:
        print("  ✗ Cannot connect to Experiment Service")


def cmd_linkdoc(parts: list):
    if len(parts) < 3:
        print("  Usage: /linkdoc <run_id> <doc_id>")
        return
    run_id, doc_id = parts[1], parts[2]
    chain_id = str(uuid.uuid4())
    msg = make_message(
        sender_uid=AGENT_UID,
        payload_type="task.analyze_results",
        chain_id=chain_id,
        route=["analystAgent", "humanGate"],
        return_to=AGENT_UID,
        ttl_seconds=600,
        run_id=run_id,
        doc_id=doc_id,
        section_name="Results",
    )
    client.publish(msg)
    print(f"  ⏳ Linking run {run_id} → doc {doc_id} (chain {chain_id[:8]}…). Waiting for AnalystAgent…")


COMMANDS = {
    "/newdoc":  cmd_newdoc,
    "/run":     cmd_run,
    "/approve": cmd_approve,
    "/reject":  cmd_reject,
    "/status":  cmd_status,
    "/newexp":  cmd_newexp,
    "/runexp":  cmd_runexp,
    "/result":  cmd_result,
    "/linkdoc": cmd_linkdoc,
}

HELP = """  Commands:
  /newdoc <type> <title> [sections="A,B,C"]
  /run write_section doc_id=<id> section=<name>
  /run generate_article doc_id=<id> sections="A,B,C"
  /approve <proposal_id>
  /reject <proposal_id> [reason]
  /status
  /newexp <objective>
  /runexp <plan_id>
  /result <run_id> <result_text>
  /linkdoc <run_id> <doc_id>"""


def main():
    t = threading.Thread(target=start_listener, daemon=True)
    t.start()
    print("Akinakes Chat Gateway. Type /help for commands.")
    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            break
        if not line:
            continue
        parts = line.split()
        cmd = parts[0].lower()
        if cmd == "/help":
            print(HELP)
        elif cmd in COMMANDS:
            COMMANDS[cmd](parts)
        else:
            print(f"  Unknown command: {cmd}. Type /help.")


if __name__ == "__main__":
    main()
