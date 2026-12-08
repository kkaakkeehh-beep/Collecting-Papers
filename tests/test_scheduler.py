"""Unit tests for src/scheduler.py."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.scheduler import (
    get_schedule_status,
    list_saved_reports,
    register_daily_schedule,
    unregister_daily_schedule,
    validate_time_str,
)


def test_validate_time_str() -> None:
    assert validate_time_str("08:00") == "08:00"
    assert validate_time_str("23:59") == "23:59"
    for bad in ("", "8:00", "25:00", "12:60", "abc"):
        with pytest.raises(ValueError):
            validate_time_str(bad)


def test_get_schedule_status_parses_found_and_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.scheduler.is_windows", lambda: True)

    def fake_found(*args, **kwargs):
        return SimpleNamespace(returncode=0, stdout="FOUND|Ready|2026-12-08T08:00:00|2026/12/09 8:00:00|", stderr="")

    res = get_schedule_status(runner=fake_found)
    assert res["registered"] is True
    assert res["state"] == "Ready"
    assert "8:00:00" in res["next_run"]

    def fake_missing(*args, **kwargs):
        return SimpleNamespace(returncode=0, stdout="NOT_FOUND", stderr="")

    res2 = get_schedule_status(runner=fake_missing)
    assert res2["registered"] is False


def test_register_and_unregister_schedule(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.scheduler.is_windows", lambda: True)
    script_dir = tmp_path / "scripts"
    script_dir.mkdir()
    (script_dir / "register_windows_task.ps1").write_text("# dummy", encoding="utf-8")

    calls = []

    def fake_runner(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout="OK", stderr="")

    ok, msg = register_daily_schedule("07:30", repo_root=tmp_path, runner=fake_runner)
    assert ok is True
    assert "07:30" in msg
    assert "-Time" in calls[0] and "07:30" in calls[0]

    ok2, msg2 = unregister_daily_schedule(repo_root=tmp_path, runner=fake_runner)
    assert ok2 is True
    assert "-Unregister" in calls[1]


def test_list_saved_reports_sorted_newest_first(tmp_path: Path) -> None:
    papers = tmp_path / "papers"
    papers.mkdir()
    (papers / "2026-12-01.md").write_text("a", encoding="utf-8")
    (papers / "2026-12-08.md").write_text("b", encoding="utf-8")
    (papers / "2026-12-05.md").write_text("c", encoding="utf-8")

    files = list_saved_reports(papers)
    assert [f.name for f in files] == ["2026-12-08.md", "2026-12-05.md", "2026-12-01.md"]
