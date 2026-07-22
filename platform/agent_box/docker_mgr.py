# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Docker subprocess wrapper — all docker operations go through here so tests can monkeypatch."""
import io
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
import logging
logger = logging.getLogger(__name__)

_AGENT_LIB = Path(__file__).parent.parent.parent / "agent_lib"

_DOCKERFILE = """\
FROM python:3.10-slim
WORKDIR /app
RUN pip install --no-cache-dir httpx openai fastapi uvicorn pydantic
COPY agent_lib/ ./agent_lib/
COPY agent.py .
ENV BUS_URL=http://localhost:8000
ENV AGENT_REGISTRY_URL=http://localhost:8005
ENV AGENT_TOKEN=""
CMD ["python", "agent.py"]
"""

_DOCKERFILE_MODULE = """\
FROM python:3.10-slim
WORKDIR /app
RUN pip install --no-cache-dir httpx fastapi uvicorn pydantic tomli
COPY agent_lib/ ./agent_lib/
COPY module/ ./module/
RUN if [ -f module/requirements.txt ]; then pip install --no-cache-dir -r module/requirements.txt; fi
ENV BUS_URL=http://localhost:8000
ENV AGENT_REGISTRY_URL=http://localhost:8005
ENV AGENT_TOKEN=""
ENV AGENT_MODULE_PATH=/app/module
CMD ["python", "module/{{ENTRY_POINT}}"]
"""


def build_image(uid: str, source_code: str) -> str:
    """Build Docker image from single-file source. Returns image tag."""
    tag = f"akinakes-agent-{uid}:latest"
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        (tmp / "agent.py").write_text(source_code, encoding="utf-8")
        (tmp / "Dockerfile").write_text(_DOCKERFILE)
        shutil.copytree(_AGENT_LIB, tmp / "agent_lib")
        result = subprocess.run(
            ["docker", "build", "-t", tag, "."],
            cwd=tmpdir, capture_output=True, text=True, timeout=180,
        )
    if result.returncode != 0:
        raise RuntimeError(f"docker build failed:\n{result.stderr[:2000]}")
    return tag


def build_image_from_zip(uid: str, zip_bytes: bytes) -> str:
    """Build Docker image from agent module zip. Returns image tag."""
    tag = f"akinakes-agent-{uid}:latest"
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        module_dir = tmp / "module"
        module_dir.mkdir()
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            zf.extractall(module_dir)

        entry_point = "main.py"
        toml_path = module_dir / "agent.toml"
        if toml_path.exists():
            try:
                import tomli
                with open(toml_path, "rb") as f:
                    manifest = tomli.load(f)
                entry_point = manifest.get("agent", {}).get("entry_point", "main.py")
            except Exception as exc:
                logger.error("unhandled exception: %s", exc, exc_info=True)
                pass

        dockerfile = _DOCKERFILE_MODULE.replace("{{ENTRY_POINT}}", entry_point)
        (tmp / "Dockerfile").write_text(dockerfile)
        shutil.copytree(_AGENT_LIB, tmp / "agent_lib")
        result = subprocess.run(
            ["docker", "build", "-t", tag, "."],
            cwd=tmpdir, capture_output=True, text=True, timeout=180,
        )
    if result.returncode != 0:
        raise RuntimeError(f"docker build failed:\n{result.stderr[:2000]}")
    return tag


def start_container(uid: str, image_tag: str, env: dict) -> str:
    """Start detached container. Returns container ID."""
    env_args = []
    for k, v in env.items():
        env_args.extend(["-e", f"{k}={v}"])
    result = subprocess.run(
        ["docker", "run", "-d", "--name", f"akinakes-{uid}", "--rm"] + env_args + [image_tag],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"docker run failed:\n{result.stderr[:2000]}")
    return result.stdout.strip()


def stop_container(container_id: str) -> None:
    subprocess.run(
        ["docker", "stop", container_id],
        capture_output=True, timeout=30, check=False,
    )


def get_container_status(container_id: str) -> str:
    result = subprocess.run(
        ["docker", "inspect", "--format", "{{.State.Status}}", container_id],
        capture_output=True, text=True, timeout=10,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def get_logs(container_id: str, tail: int = 100) -> str:
    result = subprocess.run(
        ["docker", "logs", "--tail", str(tail), container_id],
        capture_output=True, text=True, timeout=15,
    )
    return (result.stdout + result.stderr).strip()
