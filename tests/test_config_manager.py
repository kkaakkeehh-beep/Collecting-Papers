"""Unit tests for src/config_manager.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.config_manager import (
    decode_config_from_param,
    encode_config_to_param,
    export_config_yaml,
    import_config_yaml,
    is_web_mode,
    load_config,
    resolve_papers_dir,
    save_config,
)
from src.presets import JOURNAL_PRESETS, get_all_preset_journals


def test_load_falls_back_to_example_and_saves_to_local(tmp_path: Path) -> None:
    example_path = tmp_path / "config.example.yaml"
    local_path = tmp_path / "config.local.yaml"

    example_path.write_text(
        """
fetch:
  days_back: 10
  max_results_display: 30
  mailto: ""
queries:
  - name: "Sample"
    query: "solar cell"
    enabled: true
exclude_keywords:
  - "erratum"
scoring:
  high_keywords:
    - "perovskite"
""",
        encoding="utf-8",
    )

    cfg, source = load_config(local_path=local_path, example_path=example_path)
    assert source == "example"
    assert cfg["fetch"]["days_back"] == 10
    assert cfg["queries"][0]["name"] == "Sample"

    cfg["fetch"]["days_back"] = 14
    save_config(cfg, local_path=local_path)
    assert local_path.exists()

    cfg2, source2 = load_config(local_path=local_path, example_path=example_path)
    assert source2 == "local"
    assert cfg2["fetch"]["days_back"] == 14


def test_export_and_import_yaml_roundtrip() -> None:
    original = {
        "fetch": {
            "days_back": 5,
            "max_results_display": 20,
            "max_results_per_query": 15,
            "mailto": "test@example.com",
        },
        "queries": [
            {"name": "Q1", "query": "machine learning", "enabled": True},
        ],
        "exclude_keywords": ["retracted"],
        "scoring": {
            "high_keywords": ["benchmark"],
            "medium_keywords": ["survey"],
            "low_keywords": ["review"],
            "priority_journals": ["Nature"],
            "watched_authors": ["Alice Smith"],
        },
        "notifications": {
            "discord_webhook_url": "",
            "slack_webhook_url": "",
            "max_items": 5,
            "notify_on_empty": False,
        },
        "summary": {
            "model": "gemini-2.5-flash",
            "auto_max_papers": 5,
        },
        "output": {
            "papers_dir": "",
        },
    }

    dumped = export_config_yaml(original)
    reloaded = import_config_yaml(dumped)
    assert reloaded == original


def test_resolve_papers_dir_and_url_strips_local_path() -> None:
    assert resolve_papers_dir({"output": {"papers_dir": ""}}) == Path("papers")
    assert resolve_papers_dir({"output": {"papers_dir": "C:/gemini/my_papers"}}) == Path(
        "C:/gemini/my_papers"
    )
    encoded = encode_config_to_param({"output": {"papers_dir": "C:/Users/secret/papers"}})
    decoded = decode_config_from_param(encoded)
    assert decoded["output"]["papers_dir"] == ""


def test_encode_and_decode_config_url_param_strips_webhooks() -> None:
    cfg = {
        "fetch": {"days_back": 14, "max_results_display": 30, "max_results_per_query": 20, "mailto": "a@b.com"},
        "queries": [{"name": "AI", "query": "llm OR transformer", "enabled": True}],
        "exclude_keywords": ["erratum"],
        "scoring": {
            "high_keywords": ["benchmark"],
            "medium_keywords": ["survey"],
            "low_keywords": ["review"],
            "priority_journals": ["Nature", "arXiv"],
            "watched_authors": ["Yoshua Bengio"],
        },
        "notifications": {
            "discord_webhook_url": "https://discord.com/api/webhooks/secret",
            "slack_webhook_url": "https://hooks.slack.com/services/secret",
            "max_items": 3,
            "notify_on_empty": True,
        },
        "summary": {
            "model": "gemini-2.5-pro",
            "auto_max_papers": 2,
        },
    }

    encoded = encode_config_to_param(cfg)
    assert isinstance(encoded, str) and len(encoded) > 0
    assert "secret" not in encoded

    decoded = decode_config_from_param(encoded)
    assert decoded["fetch"]["days_back"] == 14
    assert decoded["queries"] == cfg["queries"]
    assert decoded["summary"] == {"model": "gemini-2.5-pro", "auto_max_papers": 2}
    # Secrets must be stripped from URL-encoded config
    assert decoded["notifications"]["discord_webhook_url"] == ""
    assert decoded["notifications"]["slack_webhook_url"] == ""


def test_decode_invalid_url_param_raises_value_error() -> None:
    for bad in ("", "   ", "!!!not-base64!!!", "YWJjZGVm"):
        with pytest.raises(ValueError):
            decode_config_from_param(bad)


def test_is_web_mode_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_MODE", "web")
    assert is_web_mode() is True
    monkeypatch.setenv("APP_MODE", "local")
    assert is_web_mode() is False


def test_journal_presets_non_empty_and_unique() -> None:
    assert len(JOURNAL_PRESETS) >= 4
    all_journals = get_all_preset_journals()
    assert "Nature" in all_journals
    assert "arXiv" in all_journals
    assert len(all_journals) == len(set(all_journals))


def test_import_invalid_yaml_raises_value_error() -> None:
    with pytest.raises(ValueError):
        import_config_yaml("")

    with pytest.raises(ValueError):
        import_config_yaml("- just a list, not a mapping")
