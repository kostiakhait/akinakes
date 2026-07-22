# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import base64
import os
from fastapi import APIRouter, HTTPException, Header
from typing import Optional

from models import BoxAgent, LoadRequest, StartRequest, StatusResponse
import storage
import docker_mgr

router = APIRouter(prefix="/agents", tags=["agents"])

_SECRET = os.getenv("AGENT_BOX_SECRET", "")


def _check_secret(x_agent_box_secret: Optional[str] = Header(default=None)) -> None:
    if _SECRET and x_agent_box_secret != _SECRET:
        raise HTTPException(403, "Invalid secret")


@router.post("/load", status_code=201)
def load_agent(req: LoadRequest,
               x_agent_box_secret: Optional[str] = Header(default=None)) -> BoxAgent:
    _check_secret(x_agent_box_secret)
    if storage.get(req.uid):
        raise HTTPException(409, f"Agent '{req.uid}' already loaded")
    if not req.zip_b64 and not req.source_code:
        raise HTTPException(400, "Either source_code or zip_b64 must be provided")
    try:
        if req.zip_b64:
            zip_bytes = base64.b64decode(req.zip_b64)
            image_tag = docker_mgr.build_image_from_zip(req.uid, zip_bytes)
        else:
            image_tag = docker_mgr.build_image(req.uid, req.source_code)
    except RuntimeError as e:
        raise HTTPException(500, str(e))

    agent = BoxAgent(uid=req.uid, image_tag=image_tag, env=req.env)
    storage.save(agent)
    return agent


@router.post("/{uid}/start")
def start_agent(uid: str, req: StartRequest = StartRequest(),
                x_agent_box_secret: Optional[str] = Header(default=None)) -> BoxAgent:
    _check_secret(x_agent_box_secret)
    agent = storage.get(uid)
    if not agent:
        raise HTTPException(404, "Agent not loaded")
    if agent.status == "running":
        raise HTTPException(409, "Agent already running")

    env = {**agent.env, **req.env}
    try:
        container_id = docker_mgr.start_container(uid, agent.image_tag, env)
    except RuntimeError as e:
        agent.status = "error"
        agent.error = str(e)
        storage.save(agent)
        raise HTTPException(500, str(e))

    agent.container_id = container_id
    agent.status = "running"
    agent.error = None
    storage.save(agent)
    return agent


@router.post("/{uid}/stop")
def stop_agent(uid: str,
               x_agent_box_secret: Optional[str] = Header(default=None)) -> BoxAgent:
    _check_secret(x_agent_box_secret)
    agent = storage.get(uid)
    if not agent:
        raise HTTPException(404, "Agent not loaded")
    if agent.container_id:
        docker_mgr.stop_container(agent.container_id)
    agent.status = "stopped"
    storage.save(agent)
    return agent


@router.get("/{uid}/status")
def get_status(uid: str,
               x_agent_box_secret: Optional[str] = Header(default=None)) -> StatusResponse:
    _check_secret(x_agent_box_secret)
    agent = storage.get(uid)
    if not agent:
        raise HTTPException(404, "Agent not loaded")

    docker_status = None
    logs = None
    if agent.container_id:
        docker_status = docker_mgr.get_container_status(agent.container_id)
        logs = docker_mgr.get_logs(agent.container_id, tail=20)

    return StatusResponse(
        uid=uid,
        status=docker_status or agent.status,
        container_id=agent.container_id,
        error=agent.error,
        logs=logs,
    )


@router.get("/{uid}/logs")
def get_logs(uid: str, tail: int = 100,
             x_agent_box_secret: Optional[str] = Header(default=None)) -> dict:
    _check_secret(x_agent_box_secret)
    agent = storage.get(uid)
    if not agent:
        raise HTTPException(404, "Agent not loaded")
    if not agent.container_id:
        raise HTTPException(404, "Container not started")
    return {"uid": uid, "logs": docker_mgr.get_logs(agent.container_id, tail=tail)}


@router.get("")
def list_agents(x_agent_box_secret: Optional[str] = Header(default=None)) -> list[BoxAgent]:
    _check_secret(x_agent_box_secret)
    return storage.list_all()
