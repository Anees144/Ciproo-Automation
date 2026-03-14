from __future__ import annotations

from pathlib import Path


def sanitize_name(name: str) -> str:
    cleaned = "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in str(name))
    return (cleaned or "step")[:64]


def screenshot_path(root: Path, step_no: int, step_name: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    file_name = f"step_{step_no:03d}_{sanitize_name(step_name)}.png"
    return root / file_name

