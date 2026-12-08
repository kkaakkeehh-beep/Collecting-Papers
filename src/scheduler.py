"""Local Windows Task Scheduler management and folder helpers for auto-collection."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_TASK_NAME = "CollectingPapers_AutoCollect"
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def is_windows() -> bool:
    return os.name == "nt"


def validate_time_str(time_str: str) -> str:
    """Validate and return HH:MM (24-hour) time string."""
    cleaned = (time_str or "").strip()
    if not _TIME_RE.match(cleaned):
        raise ValueError("時刻は HH:MM 形式（例: 08:00）で指定してください。")
    return cleaned


def get_schedule_status(
    task_name: str = DEFAULT_TASK_NAME,
    runner: Optional[Any] = None,
) -> Dict[str, Any]:
    """Query Windows Task Scheduler status for the auto-collect task."""
    if not is_windows():
        return {"supported": False, "registered": False, "detail": "Windows 専用機能です。"}

    run_fn = runner or subprocess.run
    ps_cmd = (
        f"$t = Get-ScheduledTask -TaskName '{task_name}' -ErrorAction SilentlyContinue; "
        "if (-not $t) { Write-Output 'NOT_FOUND'; exit 0 }; "
        "$info = Get-ScheduledTaskInfo -TaskName $t.TaskName; "
        "$trig = ($t.Triggers | Select-Object -First 1); "
        "$start = if ($trig -and $trig.StartBoundary) { $trig.StartBoundary } else { '' }; "
        "Write-Output ('FOUND|' + $t.State + '|' + $start + '|' + $info.NextRunTime + '|' + $info.LastRunTime)"
    )
    try:
        proc = run_fn(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        out = (proc.stdout or "").strip()
        if out.startswith("FOUND|"):
            parts = out.split("|")
            return {
                "supported": True,
                "registered": True,
                "state": parts[1] if len(parts) > 1 else "Ready",
                "start_boundary": parts[2] if len(parts) > 2 else "",
                "next_run": parts[3] if len(parts) > 3 else "",
                "last_run": parts[4] if len(parts) > 4 else "",
            }
        return {"supported": True, "registered": False}
    except Exception as exc:
        return {"supported": True, "registered": False, "error": str(exc)}


def register_daily_schedule(
    time_str: str,
    repo_root: Optional[Path] = None,
    task_name: str = DEFAULT_TASK_NAME,
    runner: Optional[Any] = None,
) -> Tuple[bool, str]:
    """Register or update the daily Windows Task Scheduler job."""
    if not is_windows():
        return False, "自動スケジュール登録は Windows のみ対応しています。"

    valid_time = validate_time_str(time_str)
    base_dir = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parent.parent
    script_path = base_dir / "scripts" / "register_windows_task.ps1"
    if not script_path.is_file():
        return False, f"登録スクリプトが見つかりません: {script_path}"

    run_fn = runner or subprocess.run
    try:
        proc = run_fn(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                "-TaskName",
                task_name,
                "-Time",
                valid_time,
            ],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0:
            return True, f"毎日 {valid_time} に自動収集を実行するよう登録しました。"
        err = (proc.stderr or proc.stdout or "").strip()
        return False, f"登録に失敗しました: {err}"
    except Exception as exc:
        return False, f"登録中にエラーが発生しました: {exc}"


def unregister_daily_schedule(
    repo_root: Optional[Path] = None,
    task_name: str = DEFAULT_TASK_NAME,
    runner: Optional[Any] = None,
) -> Tuple[bool, str]:
    """Unregister the daily Windows Task Scheduler job."""
    if not is_windows():
        return False, "Windows 専用機能です。"

    base_dir = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parent.parent
    script_path = base_dir / "scripts" / "register_windows_task.ps1"
    run_fn = runner or subprocess.run
    try:
        proc = run_fn(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                "-TaskName",
                task_name,
                "-Unregister",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0:
            return True, "毎朝の自動収集スケジュールを解除しました。"
        err = (proc.stderr or proc.stdout or "").strip()
        return False, f"解除に失敗しました: {err}"
    except Exception as exc:
        return False, f"解除中にエラーが発生しました: {exc}"


def list_saved_reports(papers_dir: Path, limit: int = 15) -> List[Path]:
    """List saved Markdown reports in papers/ sorted newest first."""
    target = Path(papers_dir)
    if not target.is_dir():
        return []
    files = sorted(target.glob("*.md"), key=lambda p: p.name, reverse=True)
    return files[:limit]


def open_papers_folder(papers_dir: Path) -> bool:
    """Open the local papers/ folder in the OS file explorer."""
    target = Path(papers_dir).resolve()
    target.mkdir(parents=True, exist_ok=True)
    try:
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]
            return True
    except Exception:
        return False
    return False
