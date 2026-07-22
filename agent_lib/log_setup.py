# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Shared logging setup for all Akinakes platform services and agents.

Usage:
    from log_setup import setup_logging
    logger = setup_logging("auth_svc")
    logger.info("Service started")
"""
import logging
import os
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

_MAX_BYTES = 100 * 1024 * 1024  # 100 MB total across all logs
_FMT = "%(asctime)s %(levelname)-8s %(name)-20s %(message)s"
_DATE = "%Y-%m-%dT%H:%M:%S"


def setup_logging(service_name: str) -> logging.Logger:
    log_dir_env = os.getenv("LOG_DIR", "")
    backup_days = int(os.getenv("LOG_BACKUP_DAYS", "30"))

    root = logging.getLogger()
    if root.handlers:
        return logging.getLogger(service_name)

    root.setLevel(logging.DEBUG)
    fmt = logging.Formatter(_FMT, datefmt=_DATE)

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setLevel(logging.INFO)
    stdout_handler.setFormatter(fmt)
    root.addHandler(stdout_handler)

    if log_dir_env:
        svc_dir = Path(log_dir_env) / service_name
        try:
            svc_dir.mkdir(parents=True, exist_ok=True)
            log_file = svc_dir / "service.log"
            file_handler = TimedRotatingFileHandler(
                log_file,
                when="midnight",
                backupCount=backup_days,
                encoding="utf-8",
                utc=True,
            )
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(fmt)
            file_handler.rotator = lambda src, dst: _rotate_with_cleanup(
                src, dst, Path(log_dir_env)
            )
            root.addHandler(file_handler)
        except Exception as exc:
            root.warning("Could not set up file logging to %s: %s", log_dir_env, exc)

    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers = []
        lg.propagate = True

    return logging.getLogger(service_name)


def _rotate_with_cleanup(src: str, dst: str, log_root: Path) -> None:
    import shutil
    try:
        shutil.move(src, dst)
    except Exception:
        pass
    _prune_logs(log_root)


def _prune_logs(log_root: Path) -> None:
    try:
        all_files = sorted(
            (f for f in log_root.rglob("*.log*") if f.is_file()),
            key=lambda f: f.stat().st_mtime,
        )
        total = sum(f.stat().st_size for f in all_files)
        for f in all_files:
            if total <= _MAX_BYTES:
                break
            try:
                size = f.stat().st_size
                f.unlink()
                total -= size
            except Exception:
                pass
    except Exception:
        pass
