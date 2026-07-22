# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File, Body
from fastapi.responses import PlainTextResponse, Response

from models import AgentRecord, RegisterRequest, PatchRequest
import storage

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("", status_code=201)
def register_agent(req: RegisterRequest) -> AgentRecord:
    if storage.get_agent(req.uid):
        raise HTTPException(409, f"Agent '{req.uid}' already registered")
    agent = AgentRecord(**req.model_dump())
    storage.save_agent(agent)
    return agent


@router.get("")
def list_agents(scope: str = None, status: str = None) -> list[AgentRecord]:
    return storage.list_agents(scope=scope, status=status)


@router.get("/{uid}")
def get_agent(uid: str) -> AgentRecord:
    agent = storage.get_agent(uid)
    if not agent:
        raise HTTPException(404, "Agent not found")
    return agent


@router.patch("/{uid}")
def patch_agent(uid: str, req: PatchRequest) -> AgentRecord:
    agent = storage.get_agent(uid)
    if not agent:
        raise HTTPException(404, "Agent not found")
    for field, value in req.model_dump(exclude_none=True).items():
        setattr(agent, field, value)
    storage.save_agent(agent)
    return agent


@router.delete("/{uid}", status_code=204)
def delete_agent(uid: str) -> None:
    if not storage.delete_agent(uid):
        raise HTTPException(404, "Agent not found")
    storage.delete_module(uid)


@router.post("/{uid}/heartbeat", status_code=204)
def heartbeat(uid: str, token: str) -> None:
    agent = storage.get_agent(uid)
    if not agent:
        raise HTTPException(404, "Agent not found")
    if agent.token != token:
        raise HTTPException(403, "Invalid token")
    storage.touch_last_seen(uid)


# ── Module upload / download ───────────────────────────────────────────────────

@router.post("/{uid}/upload", status_code=200)
async def upload_module(uid: str, file: UploadFile = File(...)) -> AgentRecord:
    """Accept a zip archive of the agent module, unpack, update contracts."""
    agent = storage.get_agent(uid)
    if not agent:
        raise HTTPException(404, "Agent not found")
    zip_bytes = await file.read()
    if not zip_bytes:
        raise HTTPException(400, "Uploaded file is empty")
    try:
        module_dir = storage.save_module(uid, zip_bytes)
    except Exception as exc:
        raise HTTPException(500, f"Failed to unpack module: {exc}")
    agent.module_path = str(module_dir)
    storage.save_agent(agent)
    return agent


@router.get("/{uid}/download")
def download_module(uid: str) -> Response:
    """Return agent module as zip (preferred) or legacy source_code as plain text."""
    agent = storage.get_agent(uid)
    if not agent:
        raise HTTPException(404, "Agent not found")

    # New-style: module directory on disk
    module_dir = storage.get_module_dir(uid)
    if module_dir:
        from agent_lib.module import pack_module
        zip_bytes = pack_module(module_dir)
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{uid}.zip"'},
        )

    # Legacy: single source_code string
    if agent.source_code:
        return Response(
            content=agent.source_code,
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{uid}.py"'},
        )

    raise HTTPException(404, "No module or source code stored for this agent")


# ── Skill management ──────────────────────────────────────────────────────────

def _skills_dir(uid: str) -> Path:
    """Return the skills directory for the given agent, or raise 404."""
    module_dir = storage.get_module_dir(uid)
    if module_dir:
        skills = module_dir / "skills"
    else:
        skills = storage.MODULES_DIR / uid / "skills"
    if not skills.exists():
        raise HTTPException(404, f"No skills directory found for agent '{uid}'")
    return skills


@router.get("/{uid}/skills")
def list_skills(uid: str) -> list[str]:
    """Return names of all skills for this agent (without .md extension)."""
    if not storage.get_agent(uid):
        raise HTTPException(404, "Agent not found")
    try:
        skills_dir = _skills_dir(uid)
    except HTTPException:
        return []
    return sorted(p.stem for p in skills_dir.glob("*.md"))


@router.get("/{uid}/skills/{name}", response_class=PlainTextResponse)
def get_skill(uid: str, name: str) -> str:
    """Return the Markdown content of a named skill."""
    if not storage.get_agent(uid):
        raise HTTPException(404, "Agent not found")
    skills_dir = _skills_dir(uid)
    path = skills_dir / f"{name}.md"
    if not path.exists():
        raise HTTPException(404, f"Skill '{name}' not found")
    return path.read_text(encoding="utf-8")


@router.put("/{uid}/skills/{name}", status_code=200)
def put_skill(uid: str, name: str, content: str = Body(..., media_type="text/plain")) -> dict:
    """Create or replace a skill's Markdown content."""
    if not storage.get_agent(uid):
        raise HTTPException(404, "Agent not found")
    try:
        skills_dir = _skills_dir(uid)
    except HTTPException:
        # Create the directory if the agent exists but has no skills yet
        base = storage.get_module_dir(uid)
        if not base:
            base = storage.MODULES_DIR / uid
        skills_dir = base / "skills"
        skills_dir.mkdir(parents=True, exist_ok=True)
    path = skills_dir / f"{name}.md"
    path.write_text(content, encoding="utf-8")
    return {"skill": name, "action": "replaced" if path.exists() else "created"}


@router.delete("/{uid}/skills/{name}", status_code=204)
def delete_skill(uid: str, name: str) -> None:
    """Delete a named skill."""
    if not storage.get_agent(uid):
        raise HTTPException(404, "Agent not found")
    skills_dir = _skills_dir(uid)
    path = skills_dir / f"{name}.md"
    if not path.exists():
        raise HTTPException(404, f"Skill '{name}' not found")
    path.unlink()
