# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

##############################################################################
#### AgentLoop — poll-process-publish cycle                               ####
##############################################################################
from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from agent_lib.client import AgentBusClient

_REGISTRY_URL   = lambda: os.getenv("AGENT_REGISTRY_URL", "")
_AGENT_TOKEN    = lambda: os.getenv("AGENT_TOKEN", "")
_MODULE_PATH    = lambda: os.getenv("AGENT_MODULE_PATH", "")
_HEARTBEAT_SECS = 30

MessageHandler = Callable[[Dict[str, Any], "AgentLoop"], None]


class AgentLoop:
    """Drives the poll → dispatch → publish cycle for an agent.

    Usage::

        loop = AgentLoop(
            client=AgentBusClient(),
            agent=make_agent("writerB", role="writer", ...),
            poll_interval=2.0,
            long_poll_seconds=5,
        )

        @loop.on("write adventure story")
        def handle_write(msg, loop):
            reply = make_reply(msg, sender_uid="writerB", payload_type="draft")
            loop.publish(reply)

        loop.run()          # blocks; Ctrl-C to stop

    Handlers are matched by checking if the registered key appears anywhere
    in ``payload.type`` (case-insensitive substring match).  Register a
    catch-all with key ``"*"``.
    """

    def __init__(
        self,
        client: AgentBusClient,
        agent: Dict[str, Any],
        poll_interval: float = 2.0,
        long_poll_seconds: int = 0,
        poll_limit: int = 10,
        logger: Optional[logging.Logger] = None,
        scope: Optional[list] = None,
        acl_service_url: Optional[str] = None,
    ):
        self._client = client
        self._agent = agent
        self._poll_interval = poll_interval
        self._long_poll_seconds = long_poll_seconds
        self._poll_limit = poll_limit
        self._handlers: Dict[str, MessageHandler] = {}
        self._running = False
        self._log = logger or logging.getLogger(f"agent.{agent.get('uid', 'unknown')}")
        self._scope = scope or []
        self._acl_url = acl_service_url or os.getenv("ACL_SERVICE_URL", "")

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def on(self, payload_type_key: str) -> Callable:
        """Decorator to register a handler for a payload type substring."""
        def decorator(fn: MessageHandler) -> MessageHandler:
            self._handlers[payload_type_key.lower()] = fn
            return fn
        return decorator

    def register(self, payload_type_key: str, handler: MessageHandler) -> None:
        """Imperative version of @loop.on()."""
        self._handlers[payload_type_key.lower()] = handler

    # ------------------------------------------------------------------
    # Publishing shortcut
    # ------------------------------------------------------------------

    def publish(self, message: Dict[str, Any]) -> Dict[str, Any]:
        result = self._client.publish(message)
        self._log.info(
            f"Published messageId={result.get('messageId')} "
            f"chainId={result.get('chainId')}"
        )
        return result

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Block and process messages until stop() is called or KeyboardInterrupt."""
        self._running = True
        self._log.info(f"AgentLoop starting uid={self._agent.get('uid')}")
        self._auto_register()
        self._start_heartbeat()
        try:
            while self._running:
                self._tick()
                if not self._long_poll_seconds:
                    time.sleep(self._poll_interval)
        except KeyboardInterrupt:
            self._log.info("AgentLoop stopped by KeyboardInterrupt")
        finally:
            self._running = False

    def stop(self) -> None:
        self._running = False

    # ------------------------------------------------------------------
    # Registry integration (optional — requires env vars)
    # ------------------------------------------------------------------

    def _auto_register(self) -> None:
        """Register with Agent Registry if AGENT_REGISTRY_URL is configured."""
        registry_url = _REGISTRY_URL()
        if not registry_url:
            return
        try:
            import httpx
            capabilities = self._agent.get("capabilities", {})
            uid    = self._agent.get("uid", "")
            role   = capabilities.get("role", "agent")
            spec   = capabilities.get("specialization", [])
            desc   = capabilities.get("description", "")
            pom    = capabilities.get("personal_office_member", False)
            # NOTE: scope here is the Registry's coarse string tier
            # ("universal"/"workspace"/"project"/"task"), unrelated to
            # agent.toml's bus-routing `scope` (a list of {room_id, recursive}
            # dicts) — the two are not interchangeable, so agent.toml's scope
            # is intentionally not read here.
            scope  = "workspace"
            module_path = _MODULE_PATH()

            # Try to read metadata from agent.toml if module path is set
            if module_path:
                try:
                    from agent_lib.module import parse_manifest
                    manifest = parse_manifest(module_path)
                    a = manifest.get("agent", {})
                    uid  = a.get("uid", uid)
                    role = a.get("role", role)
                    spec = a.get("specialization", spec)
                    desc = a.get("description", desc)
                    pom  = a.get("personal_office_member", pom)
                except Exception as exc:
                    logger.error("unhandled exception: %s", exc, exc_info=True)
                    pass

            r = httpx.post(
                f"{registry_url}/agents",
                json={"uid": uid, "role": role, "specialization": spec,
                      "scope": scope, "deployment_mode": "unmanaged",
                      "description": desc, "personal_office_member": pom},
                timeout=5,
            )
            if r.status_code == 201:
                token = r.json().get("token", "")
                if token:
                    os.environ["AGENT_TOKEN"] = token
                self._log.info(f"Registered uid={uid} in Registry")
            elif r.status_code == 409:
                self._log.debug(f"Already registered uid={uid}")
        except Exception as exc:
            self._log.warning(f"Auto-register failed (non-fatal): {exc}")

    def _start_heartbeat(self) -> None:
        """Start background heartbeat thread if AGENT_REGISTRY_URL is configured."""
        if not _REGISTRY_URL():
            return
        t = threading.Thread(target=self._heartbeat_loop, daemon=True)
        t.start()

    def _heartbeat_loop(self) -> None:
        while self._running:
            time.sleep(_HEARTBEAT_SECS)
            if not self._running:
                break
            self._send_heartbeat()

    def _send_heartbeat(self) -> None:
        registry_url = _REGISTRY_URL()
        token        = _AGENT_TOKEN()
        uid          = self._agent.get("uid", "")
        if not (registry_url and token and uid):
            return
        try:
            import httpx
            httpx.post(
                f"{registry_url}/agents/{uid}/heartbeat",
                params={"token": token},
                timeout=5,
            )
        except Exception as exc:
            self._log.debug(f"Heartbeat failed (non-fatal): {exc}")

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _tick(self) -> None:
        try:
            result = self._client.poll(
                agent=self._agent,
                limit=self._poll_limit,
                wait_seconds=self._long_poll_seconds,
            )
        except Exception as exc:
            self._log.error(f"Poll failed: {exc}")
            time.sleep(self._poll_interval)
            return

        for item in result.get("messages", []):
            self._dispatch(item)

    def _dispatch(self, delivery_item: Dict[str, Any]) -> None:
        msg = delivery_item.get("message", {})
        payload_type = (msg.get("payload") or {}).get("type", "")
        self._log.info(
            f"Received deliveryId={delivery_item.get('deliveryId')} "
            f"type={payload_type!r} score={delivery_item.get('matchScore')}"
        )

        if not self._intake(msg):
            self._log.debug(f"Intake gate dropped message type={payload_type!r}")
            return

        handler = self._find_handler(payload_type)
        if handler is None:
            self._log.warning(f"No handler for type={payload_type!r}")
            return

        try:
            handler(msg, self)
        except Exception as exc:
            logger.error("unhandled exception: %s", exc, exc_info=True)
            self._log.exception(
                f"Handler raised for type={payload_type!r}"
            )

    def _intake(self, msg: Dict[str, Any]) -> bool:
        """3-stage intake gate — only active for chat.message payloads."""
        payload = msg.get("payload") or {}
        if "chat.message" not in payload.get("type", ""):
            return True  # non-chat messages bypass the gate

        room_id    = payload.get("room_id", "")
        sender_uid = payload.get("sender_uid", "")
        agent_uid  = self._agent.get("uid", "")

        # Check if this message is directly addressed to this agent
        routing = (msg.get("envelope") or {}).get("routing") or {}
        directly_addressed = agent_uid in (routing.get("targetAgentUids") or [])

        # Stage 1 — scope filter (skipped for direct addressing)
        if not directly_addressed and self._scope:
            from agent_lib.scope import match_scope
            if not match_scope(self._scope, room_id):
                self._log.debug(f"Intake stage-1 (scope) rejected room_id={room_id!r}")
                return False

        # Stage 2 — ACL check (always applies, even for direct addressing)
        if sender_uid and not self._acl_allows(sender_uid, agent_uid):
            self._log.debug(f"Intake stage-2 (ACL) rejected sender={sender_uid!r}")
            return False

        return True

    def _acl_allows(self, sender_uid: str, agent_uid: str) -> bool:
        """Return True if sender is allowed to use this agent. Fail-open."""
        if not self._acl_url:
            return True
        try:
            import httpx
            resp = httpx.post(
                f"{self._acl_url}/check",
                json={
                    "subject":     sender_uid,
                    "object_type": "agent",
                    "object_id":   agent_uid,
                    "operation":   "use",
                },
                timeout=3,
            )
            return bool(resp.json().get("allowed", True))
        except Exception as exc:
            self._log.error("unhandled exception: %s", exc, exc_info=True)
            return True  # fail-open: ACL service unavailable → allow

    def _find_handler(self, payload_type: str) -> Optional[MessageHandler]:
        pt_lower = payload_type.lower()
        for key, fn in self._handlers.items():
            if key == "*" or key in pt_lower:
                return fn
        return None
