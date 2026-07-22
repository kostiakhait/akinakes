# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import sys
import logging
import pytest
from pathlib import Path

ROOT = Path(__file__).parent.parent

for _p in [
    ROOT / "platform" / "shared",
    ROOT / "platform" / "document_service",
    ROOT / "platform" / "skill_registry",
    ROOT / "platform" / "human_gate",
    ROOT / "platform" / "chat_gateway",
    ROOT / "agents" / "writer",
    ROOT,
]:
    p = str(_p)
    if p not in sys.path:
        sys.path.insert(0, p)


class MockLoop:
    """Captures published messages; passed as the `loop` arg to handlers."""
    def __init__(self):
        self.published = []
        self._log = logging.getLogger("test.mock_loop")

    def publish(self, msg):
        self.published.append(msg)

    def last(self):
        return self.published[-1] if self.published else None

    def of_type(self, payload_type):
        return [m for m in self.published if m["payload"]["type"] == payload_type]


@pytest.fixture
def mock_loop():
    return MockLoop()


@pytest.fixture
def doc_client(tmp_path, monkeypatch):
    """FastAPI TestClient for Document Service with isolated temp DB.

    phase7/conftest.py inserts acl_service at sys.path[0] at module level
    (needed for collection).  We counter that here by putting document_service
    back at the front and clearing any cached 'storage'/'main' modules so the
    Document Service's own storage is always used.
    """
    _doc_svc = str(ROOT / "platform" / "document_service")
    monkeypatch.syspath_prepend(_doc_svc)

    # Clear stale module cache so imports pick up the right files from sys.path
    for _mod in list(sys.modules):
        if _mod in ("storage", "models", "main") or _mod.startswith("api."):
            monkeypatch.delitem(sys.modules, _mod, raising=False)

    import storage
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "docs.db")
    storage.init_db()
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as client:
        yield client


@pytest.fixture
def pending_db(tmp_path, monkeypatch):
    """Isolated Human Gate pending store."""
    import pending
    monkeypatch.setattr(pending, "DB_PATH", tmp_path / "pending.db")
    pending.init_db()
    return pending
