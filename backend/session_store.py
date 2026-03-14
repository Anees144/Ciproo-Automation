from __future__ import annotations

import json
import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_LOCK = threading.Lock()


def _default_session_dir() -> Path:
    override = os.getenv("CIPROO_SESSION_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    data_root = os.getenv("CIPROO_DATA_DIR", "").strip()
    if data_root:
        return Path(data_root).expanduser().resolve() / "sessions"

    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "ciproo_data" / "sessions")
    else:
        candidates.append(Path(__file__).resolve().parent / "sessions")
    candidates.append(Path.home() / ".ciproo" / "sessions")

    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return candidate
        except Exception:
            continue
    return candidates[0]


_DEFAULT_DIR = _default_session_dir()


def _session_dir() -> Path:
    raw = os.getenv("CIPROO_SESSION_DIR", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return _DEFAULT_DIR


def _session_file(kind: str) -> Path:
    safe = str(kind or "default").strip().lower()
    if safe not in {"admin", "user"}:
        safe = "default"
    return _session_dir() / f"{safe}.json"


def save_session(kind: str, token: str, user: dict[str, Any] | None = None) -> None:
    if not token:
        return
    payload = {
        "token": str(token),
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "user": user or {},
    }
    path = _session_file(kind)
    try:
        with _LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
    except Exception:
        pass


def load_session(kind: str) -> dict[str, Any] | None:
    path = _session_file(kind)
    try:
        with _LOCK:
            if not path.exists():
                return None
            raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            return None
        data = json.loads(raw)
        token = str(data.get("token", "")).strip()
        if not token:
            return None
        return {"token": token, "user": data.get("user", {}), "saved_at": data.get("saved_at", "")}
    except Exception:
        return None


def clear_session(kind: str) -> None:
    path = _session_file(kind)
    try:
        with _LOCK:
            if path.exists():
                path.unlink()
    except Exception:
        pass
