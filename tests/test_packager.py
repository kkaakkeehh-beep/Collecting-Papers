"""Unit tests for src/packager.py."""

from __future__ import annotations

import io
import zipfile

from src.packager import build_local_app_zip


def test_build_local_app_zip_contains_core_files_and_sanitized_config() -> None:
    cfg = {
        "fetch": {"days_back": 10},
        "queries": [{"name": "TestQ", "query": "solid-state battery", "enabled": True}],
        "notifications": {
            "discord_webhook_url": "https://discord.com/api/webhooks/secret",
            "slack_webhook_url": "https://hooks.slack.com/services/secret",
        },
    }
    raw_zip = build_local_app_zip(current_config=cfg, include_current_config=True)
    with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
        names = set(zf.namelist())
        assert "Collecting-Papers/app.py" in names
        assert "Collecting-Papers/auto_collect.py" in names
        assert "Collecting-Papers/launch_desktop.py" in names
        assert "Collecting-Papers/scripts/start_app.bat" in names
        assert "Collecting-Papers/scripts/register_windows_task.ps1" in names
        assert "Collecting-Papers/config.local.yaml" in names

        local_yaml = zf.read("Collecting-Papers/config.local.yaml").decode("utf-8")
        assert "solid-state battery" in local_yaml
        assert "secret" not in local_yaml


def test_build_local_app_zip_without_current_config() -> None:
    raw_zip = build_local_app_zip(current_config={"fetch": {"days_back": 5}}, include_current_config=False)
    with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
        assert "Collecting-Papers/config.local.yaml" not in zf.namelist()
