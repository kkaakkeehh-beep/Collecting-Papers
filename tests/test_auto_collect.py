"""Unit tests for auto_collect.py CLI."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from auto_collect import run_auto_collect
from src.collector import Paper


def test_auto_collect_dry_run_does_not_write_files(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        """
fetch:
  days_back: 7
  max_results_display: 10
queries:
  - name: "AI"
    query: "machine learning"
    enabled: true
""",
        encoding="utf-8",
    )

    sample_paper = Paper(
        openalex_id="https://openalex.org/W10",
        doi="https://doi.org/10.1000/x",
        title="Dry Run Paper",
        authors=["Bob"],
        publication_date="2026-12-08",
        venue="arXiv",
        abstract="Abstract",
        matched_queries=["AI"],
        score=5,
    )
    stats = {
        "queries_run": 1,
        "raw_fetched": 1,
        "after_dedup": 1,
        "excluded_collected": 0,
        "excluded_noise": 0,
        "returned": 1,
        "errors": [],
    }

    papers_dir = tmp_path / "papers"
    with patch("auto_collect.collect_papers", return_value=([sample_paper], stats)) as mock_collect:
        exit_code = run_auto_collect(
            [
                "--config",
                str(cfg_path),
                "--papers-dir",
                str(papers_dir),
                "--dry-run",
            ]
        )

    assert exit_code == 0
    assert not papers_dir.exists()
    assert mock_collect.call_args.kwargs["save_new_ids"] is False


def test_auto_collect_saves_markdown_and_notifies(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        """
fetch:
  days_back: 7
queries:
  - name: "AI"
    query: "llm"
    enabled: true
""",
        encoding="utf-8",
    )

    sample_paper = Paper(
        openalex_id="https://openalex.org/W20",
        doi="https://doi.org/10.1000/y",
        title="Saved Paper",
        authors=["Alice"],
        publication_date="2026-12-08",
        venue="Nature",
        abstract="Abstract text",
        matched_queries=["AI"],
        score=8,
    )
    stats = {
        "queries_run": 1,
        "raw_fetched": 1,
        "after_dedup": 1,
        "excluded_collected": 0,
        "excluded_noise": 0,
        "returned": 1,
        "errors": [],
    }

    papers_dir = tmp_path / "papers"
    ids_path = tmp_path / "data" / "collected_ids.json"

    with patch("auto_collect.collect_papers", return_value=([sample_paper], stats)), patch(
        "auto_collect.send_notifications", return_value={"discord": True, "slack": False}
    ) as mock_notify:
        exit_code = run_auto_collect(
            [
                "--config",
                str(cfg_path),
                "--papers-dir",
                str(papers_dir),
                "--collected-ids",
                str(ids_path),
            ]
        )

    assert exit_code == 0
    md_files = list(papers_dir.glob("*.md"))
    assert len(md_files) == 1
    assert "Saved Paper" in md_files[0].read_text(encoding="utf-8")
    assert mock_notify.call_count == 1


def test_auto_collect_uses_output_papers_dir_from_config(tmp_path: Path) -> None:
    custom_dir = tmp_path / "custom_papers"
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        f"""
fetch:
  days_back: 7
queries:
  - name: "AI"
    query: "llm"
    enabled: true
output:
  papers_dir: "{custom_dir.as_posix()}"
""",
        encoding="utf-8",
    )

    sample_paper = Paper(
        openalex_id="https://openalex.org/W30",
        doi="https://doi.org/10.1000/z",
        title="Custom Dir Paper",
        authors=["Alice"],
        publication_date="2026-12-08",
        venue="Nature",
        abstract="Abstract text",
        matched_queries=["AI"],
        score=9,
    )
    stats = {
        "queries_run": 1,
        "raw_fetched": 1,
        "after_dedup": 1,
        "excluded_collected": 0,
        "excluded_noise": 0,
        "returned": 1,
        "errors": [],
    }
    ids_path = tmp_path / "data" / "collected_ids.json"

    with patch("auto_collect.collect_papers", return_value=([sample_paper], stats)), patch(
        "auto_collect.send_notifications", return_value={"discord": False, "slack": False}
    ):
        exit_code = run_auto_collect(
            [
                "--config",
                str(cfg_path),
                "--collected-ids",
                str(ids_path),
            ]
        )

    assert exit_code == 0
    md_files = list(custom_dir.glob("*.md"))
    assert len(md_files) == 1
    assert "Custom Dir Paper" in md_files[0].read_text(encoding="utf-8")
