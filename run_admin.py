from __future__ import annotations

import ctypes
import os
import socket
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

from streamlit.web import cli as stcli


def _configure_runtime_storage() -> None:
    if os.getenv("CIPROO_DATA_DIR", "").strip():
        return
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent
    data_root = base / "ciproo_data"
    os.environ.setdefault("CIPROO_DATA_DIR", str(data_root))
    os.environ.setdefault("CIPROO_SESSION_DIR", str(data_root / "sessions"))


def _runtime_base() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent


def _resolve_app(script_name: str) -> Path:
    base = _runtime_base()
    candidate = base / script_name
    if candidate.exists():
        return candidate
    exe_dir = Path(sys.executable).resolve().parent
    candidate = exe_dir / script_name
    return candidate


def _wait_for_port(host: str, port: int, timeout_seconds: float = 25.0) -> bool:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.4)
            if sock.connect_ex((host, port)) == 0:
                return True
        time.sleep(0.25)
    return False


def _pick_available_port(host: str, preferred_port: int, max_checks: int = 25) -> int:
    # Admin runner stays on even ports: 8502, 8504, 8506...
    start = int(preferred_port)
    for candidate in range(start, start + (max_checks * 2), 2):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.4)
            if sock.connect_ex((host, candidate)) != 0:
                return candidate
    return int(preferred_port)


def _open_browser_when_ready(url: str, host: str, port: int) -> None:
    def _worker() -> None:
        _wait_for_port(host, port)
        webbrowser.open_new_tab(url)

    threading.Thread(target=_worker, daemon=True).start()


def _write_boot_log(content: str, filename: str) -> str:
    targets = []
    if getattr(sys, "frozen", False):
        targets.append(Path(sys.executable).resolve().parent)
    targets.append(Path.cwd())
    targets.append(Path(__file__).resolve().parent)

    for target in targets:
        try:
            target.mkdir(parents=True, exist_ok=True)
            log_path = target / filename
            log_path.write_text(content, encoding="utf-8")
            return str(log_path)
        except Exception:
            continue
    return "Unable to write startup log file."


def _show_error_dialog(title: str, message: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
    except Exception:
        pass


if __name__ == "__main__":
    host = "127.0.0.1"
    port = _pick_available_port(host, 8502)
    try:
        _configure_runtime_storage()
        app = _resolve_app("admin_panel.py")
        if not app.exists():
            raise FileNotFoundError(f"Unable to locate app script: {app}")

        url = f"http://{host}:{port}"
        _open_browser_when_ready(url, host, port)

        sys.argv = [
            "streamlit",
            "run",
            str(app),
            "--global.developmentMode=false",
            f"--server.address={host}",
            f"--server.port={port}",
            "--server.headless=true",
            "--server.fileWatcherType=none",
            "--browser.gatherUsageStats=false",
        ]
        raise SystemExit(stcli.main())
    except Exception:
        details = traceback.format_exc()
        log_path = _write_boot_log(details, "ciproo_admin_boot.log")
        _show_error_dialog(
            "Ciproo Admin Panel Startup Error",
            f"The app could not start.\n\nLog: {log_path}",
        )
        raise SystemExit(1)
