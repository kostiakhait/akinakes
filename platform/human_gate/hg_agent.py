# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import subprocess
import sys
import os

REQUIRED = [("httpx", "httpx"), ("pydantic", "pydantic")]
for import_name, pip_name in REQUIRED:
    try:
        __import__(import_name)
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import httpx
from agent_lib import AgentBusClient, AgentLoop
from agent_lib.builders import make_agent, make_message

from pending import init_db, park, get, remove

DOCUMENT_SERVICE_URL = os.getenv("DOCUMENT_SERVICE_URL", "http://localhost:8001")
EXPERIMENT_SERVICE_URL = os.getenv("EXPERIMENT_SERVICE_URL", "http://localhost:8002")
BUS_URL = os.getenv("BUS_URL", "http://localhost:8000")
AGENT_UID = "humanGate"

client = AgentBusClient(BUS_URL)
agent = make_agent(AGENT_UID, role="human_gate", description="human gate approval workflow")
loop = AgentLoop(client, agent, long_poll_seconds=5)

init_db()


def _draft_handler(msg, loop):
    """Parks any proposal type and sends approval_request."""
    proposal_id = park(msg)
    payload = msg["payload"]
    return_to = msg["envelope"]["routing"].get("returnTo") or "chatGateway"

    notification = make_message(
        sender_uid=AGENT_UID,
        payload_type="system.approval_request",
        chain_id=msg["envelope"]["chainId"],
        parent_id=msg["envelope"]["messageId"],
        ttl_seconds=3600,
        target_agent_uids=[return_to],
        proposal_id=proposal_id,
        doc_id=payload.get("doc_id"),
        section_name=payload.get("section_name"),
        preview=payload.get("content", payload.get("objective", ""))[:200],
    )
    loop.publish(notification)


@loop.on("result.section_draft")
def on_draft(msg, loop):
    _draft_handler(msg, loop)


@loop.on("result.plan_draft")
def on_plan_draft(msg, loop):
    _draft_handler(msg, loop)


@loop.on("result.analysis_draft")
def on_analysis_draft(msg, loop):
    _draft_handler(msg, loop)


@loop.on("result.article_draft")
def on_article_draft(msg, loop):
    _draft_handler(msg, loop)


@loop.on("system.approval_granted")
def on_approve(msg, loop):
    proposal_id = msg["payload"].get("proposal_id")
    parked = get(proposal_id)
    if not parked:
        return

    proposal_type = parked["payload"].get("type", "result.section_draft")
    if proposal_type == "result.article_draft":
        _approve_article_draft(parked, proposal_id, loop)
    elif proposal_type == "result.plan_draft":
        _approve_plan(parked, proposal_id, loop)
    elif proposal_type == "result.analysis_draft":
        _approve_analysis(parked, proposal_id, loop)
    else:
        _approve_section_draft(parked, proposal_id, loop)


def _approve_article_draft(parked, proposal_id, loop):
    """Save all sections from a batch article draft, create one document version."""
    payload = parked["payload"]
    chain_id = parked["envelope"]["chainId"]
    doc_id = payload["doc_id"]
    sections = payload.get("sections", [])  # [{name, content}]

    with httpx.Client() as http:
        doc_resp = http.get(f"{DOCUMENT_SERVICE_URL}/documents/{doc_id}")
        if doc_resp.status_code != 200:
            loop._log.error(f"Document {doc_id} not found")
            return
        doc = doc_resp.json()
        existing_by_name = {s["title"]: s for s in doc.get("sections", [])}
        section_ids = []

        for i, section in enumerate(sections):
            name = section["name"]
            content = section["content"]
            if name in existing_by_name:
                sid = existing_by_name[name]["id"]
                http.patch(
                    f"{DOCUMENT_SERVICE_URL}/documents/{doc_id}/sections/{sid}",
                    json={"content": content, "agent_uid": AGENT_UID, "chain_id": chain_id},
                )
            else:
                resp = http.post(
                    f"{DOCUMENT_SERVICE_URL}/documents/{doc_id}/sections",
                    json={"title": name, "content": content, "order": i + 1},
                )
                sid = resp.json()["id"]
            section_ids.append(sid)

    remove(proposal_id)

    for sid in section_ids:
        loop.publish(make_message(
            sender_uid=AGENT_UID,
            payload_type="event.section_written",
            chain_id=chain_id,
            ttl_seconds=86400,
            entity_id=sid,
            service="document_service",
            section_id=sid,
        ))
    loop.publish(make_message(
        sender_uid=AGENT_UID,
        payload_type="event.document_version_created",
        chain_id=chain_id,
        ttl_seconds=86400,
        entity_id=doc_id,
        service="document_service",
    ))

    return_to = parked["envelope"]["routing"].get("returnTo")
    if return_to:
        loop.publish(make_message(
            sender_uid=AGENT_UID,
            payload_type="result.sections_saved",
            chain_id=chain_id,
            ttl_seconds=600,
            target_agent_uids=[return_to],
            doc_id=doc_id,
            sections_saved=len(sections),
        ))


def _approve_section_draft(parked, proposal_id, loop):
    payload = parked["payload"]
    chain_id = parked["envelope"]["chainId"]
    doc_id = payload["doc_id"]
    section_name = payload["section_name"]
    content = payload["content"]

    with httpx.Client() as http:
        doc_resp = http.get(f"{DOCUMENT_SERVICE_URL}/documents/{doc_id}")
        if doc_resp.status_code != 200:
            loop._log.error(f"Document {doc_id} not found in Document Service")
            return
        doc = doc_resp.json()
        existing = next((s for s in doc["sections"] if s["title"] == section_name), None)
        if existing:
            http.patch(
                f"{DOCUMENT_SERVICE_URL}/documents/{doc_id}/sections/{existing['id']}",
                json={"content": content, "agent_uid": AGENT_UID, "chain_id": chain_id},
            )
            section_id = existing["id"]
        else:
            resp = http.post(
                f"{DOCUMENT_SERVICE_URL}/documents/{doc_id}/sections",
                json={"title": section_name, "content": content, "order": 1},
            )
            section_id = resp.json()["id"]

    remove(proposal_id)

    # Post-write audit events (REQ-AUDIT-05)
    for event_type, extra in [
        ("event.section_written", {"section_id": section_id}),
        ("event.edit_accepted", {"proposal_id": proposal_id}),
    ]:
        loop.publish(make_message(
            sender_uid=AGENT_UID,
            payload_type=event_type,
            chain_id=chain_id,
            ttl_seconds=86400,
            entity_id=section_id,
            service="document_service",
            **extra,
        ))

    return_to = parked["envelope"]["routing"].get("returnTo")
    if return_to:
        loop.publish(make_message(
            sender_uid=AGENT_UID,
            payload_type="result.section_saved",
            chain_id=chain_id,
            ttl_seconds=600,
            target_agent_uids=[return_to],
            doc_id=doc_id,
            section_name=section_name,
        ))


def _approve_plan(parked, proposal_id, loop):
    payload = parked["payload"]
    chain_id = parked["envelope"]["chainId"]

    with httpx.Client() as http:
        resp = http.post(
            f"{EXPERIMENT_SERVICE_URL}/experiments/plans",
            json={
                "title": payload.get("title", payload.get("objective", "")[:60]),
                "objective": payload.get("objective", ""),
                "hypothesis": payload.get("hypothesis"),
                "methodology": payload.get("methodology"),
                "chain_id": chain_id,
            },
        )
        if resp.status_code != 201:
            loop._log.error(f"Failed to save plan: {resp.text}")
            return
        plan = resp.json()
        plan_id = plan["id"]

        http.patch(
            f"{EXPERIMENT_SERVICE_URL}/experiments/plans/{plan_id}/status",
            json={"status": "approved", "approved_by": AGENT_UID},
        )

    remove(proposal_id)

    loop.publish(make_message(
        sender_uid=AGENT_UID,
        payload_type="event.plan_saved",
        chain_id=chain_id,
        ttl_seconds=86400,
        entity_id=plan_id,
        service="experiment_service",
        proposal_id=proposal_id,
    ))

    return_to = parked["envelope"]["routing"].get("returnTo")
    if return_to:
        loop.publish(make_message(
            sender_uid=AGENT_UID,
            payload_type="result.plan_saved",
            chain_id=chain_id,
            ttl_seconds=600,
            target_agent_uids=[return_to],
            plan_id=plan_id,
            title=payload.get("title"),
            objective=payload.get("objective"),
        ))


def _approve_analysis(parked, proposal_id, loop):
    payload = parked["payload"]
    chain_id = parked["envelope"]["chainId"]
    doc_id = payload["doc_id"]
    section_name = payload.get("section_name", "Results")
    content = payload["content"]

    with httpx.Client() as http:
        doc_resp = http.get(f"{DOCUMENT_SERVICE_URL}/documents/{doc_id}")
        if doc_resp.status_code != 200:
            loop._log.error(f"Document {doc_id} not found")
            return
        doc = doc_resp.json()
        existing = next((s for s in doc["sections"] if s["title"] == section_name), None)
        if existing:
            http.patch(
                f"{DOCUMENT_SERVICE_URL}/documents/{doc_id}/sections/{existing['id']}",
                json={"content": content, "agent_uid": AGENT_UID, "chain_id": chain_id},
            )
            section_id = existing["id"]
        else:
            resp = http.post(
                f"{DOCUMENT_SERVICE_URL}/documents/{doc_id}/sections",
                json={"title": section_name, "content": content, "order": 1},
            )
            section_id = resp.json()["id"]

    remove(proposal_id)

    for event_type, extra in [
        ("event.section_written", {"section_id": section_id}),
        ("event.edit_accepted", {"proposal_id": proposal_id}),
        ("event.document_version_created", {"doc_id": doc_id}),
    ]:
        loop.publish(make_message(
            sender_uid=AGENT_UID,
            payload_type=event_type,
            chain_id=chain_id,
            ttl_seconds=86400,
            entity_id=section_id,
            service="document_service",
            **extra,
        ))

    return_to = parked["envelope"]["routing"].get("returnTo")
    if return_to:
        loop.publish(make_message(
            sender_uid=AGENT_UID,
            payload_type="result.section_saved",
            chain_id=chain_id,
            ttl_seconds=600,
            target_agent_uids=[return_to],
            doc_id=doc_id,
            section_name=section_name,
        ))


@loop.on("system.approval_rejected")
def on_reject(msg, loop):
    proposal_id = msg["payload"].get("proposal_id")
    parked = get(proposal_id)
    if not parked:
        return

    chain_id = parked["envelope"]["chainId"]
    proposal_type = parked["payload"].get("type", "result.section_draft")
    remove(proposal_id)

    loop.publish(make_message(
        sender_uid=AGENT_UID,
        payload_type="event.edit_rejected",
        chain_id=chain_id,
        ttl_seconds=86400,
        entity_id=proposal_id,
        service="document_service" if proposal_type != "result.plan_draft" else "experiment_service",
        comment=msg["payload"].get("comment", ""),
    ))

    return_to = parked["envelope"]["routing"].get("returnTo")
    if return_to:
        result_type = (
            "result.plan_rejected" if proposal_type == "result.plan_draft"
            else "result.section_rejected"
        )
        loop.publish(make_message(
            sender_uid=AGENT_UID,
            payload_type=result_type,
            chain_id=chain_id,
            ttl_seconds=600,
            target_agent_uids=[return_to],
            proposal_id=proposal_id,
            comment=msg["payload"].get("comment", ""),
        ))


if __name__ == "__main__":
    loop.run()
