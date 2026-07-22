# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

##############################################################################
#### ReplyWaiter — wait for a reply with timeout + late-response handling ####
##############################################################################
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, Optional

from agent_lib.client import AgentBusClient
import logging
logger = logging.getLogger(__name__)


class ReplyWaiter:
    """Wait for a reply to a published message, with configurable timeout handling.

    Usage::

        waiter = ReplyWaiter(
            client=client,
            receiver_uid="clientX",
            chain_id=chain_id,
            timeout_seconds=30,
            on_late="notify",           # or "discard"
            on_late_arrived=my_callback,# called when late reply arrives
        )
        msg, status = waiter.wait()
        # status: "ok" | "timeout"

        # If on_late="notify" and you want to manually retrieve the late reply:
        late = waiter.claim_late(wait_seconds=10)

    Parameters
    ----------
    on_late : "discard" | "notify"
        ``discard``  — after timeout, stop all polling; any late reply is ignored.
        ``notify``   — after timeout, keep a background thread polling for the
                       late reply.  When it arrives ``on_late_arrived`` is called
                       (if provided) and ``claim_late()`` returns it.
    poll_interval : float
        Seconds between poll attempts while waiting.
    late_watch_seconds : int
        How long (in seconds) the background watcher runs when on_late="notify".
    """

    STATUS_OK = "ok"
    STATUS_TIMEOUT = "timeout"

    def __init__(
        self,
        client: AgentBusClient,
        receiver_uid: str,
        chain_id: str,
        timeout_seconds: float,
        on_late: str = "discard",
        poll_interval: float = 1.0,
        late_watch_seconds: int = 300,
        on_late_arrived: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        if on_late not in ("discard", "notify"):
            raise ValueError("on_late must be 'discard' or 'notify'")

        self._client = client
        self._receiver_uid = receiver_uid
        self._chain_id = chain_id
        self._timeout_seconds = timeout_seconds
        self._on_late = on_late
        self._poll_interval = poll_interval
        self._late_watch_seconds = late_watch_seconds
        self._on_late_arrived = on_late_arrived

        self._late_message: Optional[Dict[str, Any]] = None
        self._late_lock = threading.Lock()
        self._late_event = threading.Event()
        self._stop_watch = threading.Event()

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def wait(self) -> tuple:
        """Block until reply arrives or timeout.

        Returns
        -------
        (message_dict, "ok")     — reply received in time
        (None, "timeout")        — deadline exceeded
        """
        deadline = time.monotonic() + self._timeout_seconds

        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            msg = self._try_fetch()
            if msg is not None:
                return msg, self.STATUS_OK
            time.sleep(min(self._poll_interval, max(remaining, 0)))

        # Timed out
        if self._on_late == "notify":
            self._start_late_watcher()

        return None, self.STATUS_TIMEOUT

    def claim_late(self, wait_seconds: float = 0) -> Optional[Dict[str, Any]]:
        """Return the late reply if it has already arrived, or wait up to
        ``wait_seconds`` for it.

        Only meaningful when ``on_late="notify"``.
        Returns ``None`` if the late reply never arrives within the window.
        """
        if self._on_late != "notify":
            return None

        if wait_seconds > 0:
            self._late_event.wait(timeout=wait_seconds)

        with self._late_lock:
            return self._late_message

    def cancel(self) -> None:
        """Stop the background late-watcher thread (if running)."""
        self._stop_watch.set()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _try_fetch(self) -> Optional[Dict[str, Any]]:
        try:
            messages = self._client.query(
                receiver_uid=self._receiver_uid,
                chain_id=self._chain_id,
                limit=1,
            )
            if messages:
                return messages[0]
        except Exception as exc:
            logger.error("unhandled exception: %s", exc, exc_info=True)
            pass
        return None

    def _start_late_watcher(self) -> None:
        t = threading.Thread(target=self._late_watch_loop, daemon=True)
        t.start()

    def _late_watch_loop(self) -> None:
        deadline = time.monotonic() + self._late_watch_seconds
        while time.monotonic() < deadline:
            if self._stop_watch.is_set():
                break
            msg = self._try_fetch()
            if msg is not None:
                with self._late_lock:
                    self._late_message = msg
                self._late_event.set()
                if self._on_late_arrived:
                    try:
                        self._on_late_arrived(msg)
                    except Exception as exc:
                        logger.error("unhandled exception: %s", exc, exc_info=True)
                        pass
                return
            time.sleep(self._poll_interval)
