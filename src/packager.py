"""Build a ready-to-run local ZIP bundle of the Collecting Papers app."""

from __future__ import annotations

import io
import zipfile
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from src.config_manager import export_config_yaml, normalize_config

# Files relative to repository root to bundle in the downloadable ZIP
BUNDLE_FILES = (
    "app.py",
    "auto_collect.py",
    "launch_desktop.py",
    "config.example.yaml",
    "requirements.txt",
    "README.md",
    ".gitignore",
    ".streamlit/config.toml",
    "src/__init__.py",
    "src/collector.py",
    "src/config_manager.py",
    "src/notifier.py",
    "src/packager.py",
    "src/presets.py",
    "src/scheduler.py",
    "assets/app_icon.ico",
    "scripts/start_app.bat",
    "scripts/install_shortcut.ps1",
    "scripts/register_windows_task.ps1",
)


def build_local_app_zip(
    current_config: Optional[Dict[str, Any]] = None,
    repo_root: Optional[Path] = None,
    include_current_config: bool = True,
    root_folder_name: str = "Collecting-Papers",
    files: Iterable[str] = BUNDLE_FILES,
) -> bytes:
    """Create an in-memory ZIP archive of the local auto-collector app.

    If include_current_config is True and current_config is provided, the user's
    current UI settings are written directly into config.local.yaml inside the
    ZIP (with webhook URLs stripped for safety) so the user can start immediately.
    """
    base_dir = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parent.parent
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_path in files:
            src_file = base_dir / rel_path
            if src_file.is_file():
                arcname = f"{root_folder_name}/{rel_path}"
                zf.write(src_file, arcname=arcname)

        if include_current_config and current_config is not None:
            safe_cfg = deepcopy(normalize_config(current_config))
            safe_cfg["notifications"]["discord_webhook_url"] = ""
            safe_cfg["notifications"]["slack_webhook_url"] = ""
            safe_cfg["output"]["papers_dir"] = ""
            yaml_str = export_config_yaml(safe_cfg)
            zf.writestr(f"{root_folder_name}/config.local.yaml", yaml_str.encode("utf-8"))

    return buffer.getvalue()
