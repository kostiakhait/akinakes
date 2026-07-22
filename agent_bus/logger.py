# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Logging setup for Agent Bus."""
import logging
import os
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

_MAX_BYTES = 100 * 1024 * 1024
_FMT = "%(asctime)s %(levelname)-8s %(name)-20s %(message)s"
_DATE = "%Y-%m-%dT%H:%M:%S"
_configured = False


def get_logger(name: str) -> logging.Logger:
    global _configured
    if not _configured:
        _configured = True
        root = logging.getLogger()
        root.setLevel(logging.DEBUG)
        fmt = logging.Formatter(_FMT, datefmt=_DATE)

        h = logging.StreamHandler(sys.stdout)
        h.setLevel(logging.INFO)
        h.setFormatter(fmt)
        root.addHandler(h)

        log_dir_env = os.getenv("LOG_DIR", "")
        if log_dir_env:
            svc_dir = Path(log_dir_env) / "agent_bus"
            try:
                svc_dir.mkdir(parents=True, exist_ok=True)
                fh = TimedRotatingFileHandler(
                    svc_dir / "service.log",
                    when="midnight",
                    backupCount=int(os.getenv("LOG_BACKUP_DAYS", "30")),
                    encoding="utf-8",
                    utc=True,
                )
                fh.setLevel(logging.DEBUG)
                fh.setFormatter(fmt)
                root.addHandler(fh)
            except Exception as exc:
                root.warning("agent_bus: could not set up file logging: %s", exc)

    return logging.getLogger(name)
