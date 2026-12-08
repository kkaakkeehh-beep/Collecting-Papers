"""Desktop window launcher for Collecting Papers.

Starts the local Streamlit server headlessly and opens it in a standalone
app window (no address bar or browser tabs) using Microsoft Edge or Chrome
app mode. Automatically stops the background server when the window closes.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent


def _find_free_port(preferred: int = 8501) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])


def _wait_for_server(port: int, timeout_seconds: float = 25.0) -> bool:
    url = f"http://127.0.0.1:{port}/_stcore/health"
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def _find_chromium_app_browser() -> Optional[str]:
    """Locate Microsoft Edge or Google Chrome executable for --app mode."""
    candidates = [
        # Microsoft Edge (pre-installed on Windows 10/11)
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        # Google Chrome
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return path
    for cmd in ("msedge", "chrome", "google-chrome", "chromium"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def main() -> int:
    port = _find_free_port(8501)
    url = f"http://127.0.0.1:{port}"

    streamlit_cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(REPO_ROOT / "app.py"),
        "--server.port",
        str(port),
        "--server.address",
        "127.0.0.1",
        "--server.headless",
        "true",
        "--browser.gatherUsageStats",
        "false",
    ]

    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    env = os.environ.copy()
    env["APP_MODE"] = "local"

    server_proc = subprocess.Popen(
        streamlit_cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )

    profile_dir: Optional[str] = None
    try:
        if not _wait_for_server(port, timeout_seconds=30.0):
            return 1

        browser_exe = _find_chromium_app_browser()
        if browser_exe:
            # Isolated profile ensures --app spawns a dedicated process we can wait on
            profile_dir = tempfile.mkdtemp(prefix="collecting_papers_ui_")
            app_proc = subprocess.Popen(
                [
                    browser_exe,
                    f"--app={url}",
                    "--window-size=1280,860",
                    f"--user-data-dir={profile_dir}",
                    "--no-first-run",
                    "--no-default-browser-check",
                ],
                cwd=str(REPO_ROOT),
            )
            app_proc.wait()
        else:
            webbrowser.open(url)
            server_proc.wait()
    finally:
        if server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        if profile_dir:
            shutil.rmtree(profile_dir, ignore_errors=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
