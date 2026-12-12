"""Job output storage: save, safely resolve and expire generated files."""

import json
import os
import re
import time
import uuid
from pathlib import Path

from app.config import Settings

FILENAME_RE = re.compile(r"^[0-9a-f]{32}_(?:redacted\.pdf|preview\.pdf|report\.json)$")
JOB_RE = re.compile(r"^[0-9a-f]{32}$")


def new_job_id() -> str:
    return uuid.uuid4().hex


def _root(settings: Settings) -> Path:
    root = Path(settings.storage_path)
    root.mkdir(parents=True, exist_ok=True)
    return root


def save(settings: Settings, job_id: str, suffix: str, data: bytes) -> str:
    name = f"{job_id}_{suffix}"
    (_root(settings) / name).write_bytes(data)
    return name


def save_report(settings: Settings, job_id: str, report: dict) -> str:
    return save(settings, job_id, "report.json", json.dumps(report, indent=2, ensure_ascii=False).encode())


def resolve(settings: Settings, filename: str):
    """Return the path of a generated file, or None. Only names we generate are accepted."""
    if not FILENAME_RE.match(filename):
        return None
    path = _root(settings) / filename
    return path if path.is_file() else None


def delete_job(settings: Settings, job_id: str) -> int:
    if not JOB_RE.match(job_id):
        return 0
    removed = 0
    for path in _root(settings).glob(f"{job_id}_*"):
        path.unlink(missing_ok=True)
        removed += 1
    return removed


def purge_expired(settings: Settings) -> int:
    """Delete generated files older than RETENTION_HOURS (0 disables)."""
    if settings.retention_hours <= 0:
        return 0
    cutoff = time.time() - settings.retention_hours * 3600
    removed = 0
    for path in _root(settings).iterdir():
        if FILENAME_RE.match(path.name) and path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)
            removed += 1
    return removed


def stats(settings: Settings) -> dict:
    files = [p for p in _root(settings).iterdir() if FILENAME_RE.match(p.name)]
    return {"files": len(files), "size_mb": round(sum(p.stat().st_size for p in files) / 1048576, 2)}
