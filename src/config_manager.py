"""Configuration management for Collecting Papers.

Loads from config.local.yaml if present, otherwise falls back to config.example.yaml.
All user edits are persisted strictly to config.local.yaml (gitignored).
"""

from __future__ import annotations

import base64
import json
import os
import zlib
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml

DEFAULT_EXAMPLE_PATH = Path("config.example.yaml")
DEFAULT_LOCAL_PATH = Path("config.local.yaml")
MAX_DECODED_PARAM_BYTES = 64 * 1024  # 64 KiB safety limit for URL params


def is_web_mode() -> bool:
    """Detect whether the app runs in shared web mode (e.g. Streamlit Community Cloud).

    Set APP_MODE=web to force web mode, or APP_MODE=local to force local mode.
    """
    explicit = os.environ.get("APP_MODE", "").strip().lower()
    if explicit == "web":
        return True
    if explicit == "local":
        return False

    # Heuristic detection for Streamlit Community Cloud
    if os.environ.get("STREAMLIT_SHARING_MODE") or os.environ.get("IS_STREAMLIT_CLOUD"):
        return True
    if Path("/mount/src").exists():
        return True
    return False


DEFAULT_CONFIG: Dict[str, Any] = {
    "fetch": {
        "days_back": 7,
        "max_results_display": 50,
        "max_results_per_query": 25,
        "mailto": "",
    },
    "queries": [],
    "exclude_keywords": [],
    "scoring": {
        "high_keywords": [],
        "medium_keywords": [],
        "low_keywords": [],
        "priority_journals": [],
        "watched_authors": [],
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


def _clean_str_list(values: Any) -> List[str]:
    if not isinstance(values, list):
        return []
    cleaned: List[str] = []
    seen = set()
    for item in values:
        text = str(item).strip()
        if text and text not in seen:
            cleaned.append(text)
            seen.add(text)
    return cleaned


def normalize_config(raw: Any) -> Dict[str, Any]:
    """Validate and fill missing fields in a configuration dictionary."""
    if not isinstance(raw, dict):
        raise ValueError("設定ファイルのルートはYAMLマッピング（辞書形式）である必要があります。")

    config = deepcopy(DEFAULT_CONFIG)

    fetch_raw = raw.get("fetch")
    if isinstance(fetch_raw, dict):
        try:
            days_back = int(fetch_raw.get("days_back", 7))
        except (TypeError, ValueError):
            days_back = 7
        try:
            max_display = int(fetch_raw.get("max_results_display", 50))
        except (TypeError, ValueError):
            max_display = 50
        try:
            max_per_query = int(fetch_raw.get("max_results_per_query", 25))
        except (TypeError, ValueError):
            max_per_query = 25

        config["fetch"]["days_back"] = max(1, min(365, days_back))
        config["fetch"]["max_results_display"] = max(1, min(500, max_display))
        config["fetch"]["max_results_per_query"] = max(1, min(200, max_per_query))
        config["fetch"]["mailto"] = str(fetch_raw.get("mailto") or "").strip()

    queries_raw = raw.get("queries")
    normalized_queries: List[Dict[str, Any]] = []
    if isinstance(queries_raw, list):
        for entry in queries_raw:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "").strip()
            query = str(entry.get("query") or "").strip()
            if not name and not query:
                continue
            normalized_queries.append(
                {
                    "name": name or query[:40],
                    "query": query,
                    "enabled": bool(entry.get("enabled", True)),
                }
            )
    config["queries"] = normalized_queries

    config["exclude_keywords"] = _clean_str_list(raw.get("exclude_keywords"))

    scoring_raw = raw.get("scoring")
    if isinstance(scoring_raw, dict):
        for key in (
            "high_keywords",
            "medium_keywords",
            "low_keywords",
            "priority_journals",
            "watched_authors",
        ):
            config["scoring"][key] = _clean_str_list(scoring_raw.get(key))

    notif_raw = raw.get("notifications")
    if isinstance(notif_raw, dict):
        config["notifications"]["discord_webhook_url"] = str(
            notif_raw.get("discord_webhook_url") or ""
        ).strip()
        config["notifications"]["slack_webhook_url"] = str(
            notif_raw.get("slack_webhook_url") or ""
        ).strip()
        try:
            max_items = int(notif_raw.get("max_items", 5))
        except (TypeError, ValueError):
            max_items = 5
        config["notifications"]["max_items"] = max(1, min(20, max_items))
        config["notifications"]["notify_on_empty"] = bool(
            notif_raw.get("notify_on_empty", False)
        )

    summary_raw = raw.get("summary")
    if isinstance(summary_raw, dict):
        model_name = str(summary_raw.get("model") or "").strip()
        config["summary"]["model"] = model_name or "gemini-2.5-flash"
        try:
            auto_max = int(summary_raw.get("auto_max_papers", 5))
        except (TypeError, ValueError):
            auto_max = 5
        config["summary"]["auto_max_papers"] = max(0, min(100, auto_max))

    output_raw = raw.get("output")
    if isinstance(output_raw, dict):
        config["output"]["papers_dir"] = str(output_raw.get("papers_dir") or "").strip()

    return config


def load_config(
    local_path: Path = DEFAULT_LOCAL_PATH,
    example_path: Path = DEFAULT_EXAMPLE_PATH,
) -> Tuple[Dict[str, Any], str]:
    """Load configuration.

    Returns:
        (config_dict, source) where source is 'local', 'example', or 'default'.
    """
    local_path = Path(local_path)
    example_path = Path(example_path)

    if local_path.exists():
        raw = yaml.safe_load(local_path.read_text(encoding="utf-8")) or {}
        return normalize_config(raw), "local"

    if example_path.exists():
        raw = yaml.safe_load(example_path.read_text(encoding="utf-8")) or {}
        return normalize_config(raw), "example"

    return deepcopy(DEFAULT_CONFIG), "default"


def save_config(
    config: Dict[str, Any],
    local_path: Path = DEFAULT_LOCAL_PATH,
) -> Path:
    """Save normalized configuration to config.local.yaml."""
    normalized = normalize_config(config)
    target = Path(local_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    yaml_text = export_config_yaml(normalized)
    target.write_text(yaml_text, encoding="utf-8")
    return target


def export_config_yaml(config: Dict[str, Any]) -> str:
    """Serialize configuration dictionary to YAML string."""
    normalized = normalize_config(config)
    return yaml.safe_dump(
        normalized,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )


def import_config_yaml(yaml_text: str) -> Dict[str, Any]:
    """Parse and validate a YAML configuration string."""
    if not yaml_text or not yaml_text.strip():
        raise ValueError("空のYAMLファイルはインポートできません。")
    try:
        raw = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        raise ValueError(f"YAMLの構文エラーです: {exc}") from exc
    return normalize_config(raw)


def encode_config_to_param(config: Dict[str, Any]) -> str:
    """Encode config into a compact zlib + URL-safe Base64 query parameter string.

    Webhook URLs in notifications are stripped before encoding so secrets are not
    accidentally leaked into shareable/bookmarked URLs.
    """
    normalized = normalize_config(config)
    safe_copy = deepcopy(normalized)
    safe_copy["notifications"]["discord_webhook_url"] = ""
    safe_copy["notifications"]["slack_webhook_url"] = ""
    safe_copy["output"]["papers_dir"] = ""

    raw_json = json.dumps(safe_copy, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = zlib.compress(raw_json, level=9)
    return base64.urlsafe_b64encode(compressed).decode("ascii").rstrip("=")


def decode_config_from_param(param: str) -> Dict[str, Any]:
    """Decode and validate a config dictionary from a URL query parameter string."""
    if not isinstance(param, str) or not param.strip():
        raise ValueError("URL設定パラメータが空です。")

    token = param.strip()
    padding = "=" * (-len(token) % 4)
    try:
        compressed = base64.urlsafe_b64decode((token + padding).encode("ascii"))
    except Exception as exc:
        raise ValueError(f"Base64デコードに失敗しました: {exc}") from exc

    try:
        decompressor = zlib.decompressobj()
        raw_bytes = decompressor.decompress(compressed, MAX_DECODED_PARAM_BYTES + 1)
        if len(raw_bytes) > MAX_DECODED_PARAM_BYTES or decompressor.unconsumed_tail:
            raise ValueError("設定パラメータのサイズが上限を超えています。")
        raw_bytes += decompressor.flush()
    except zlib.error as exc:
        raise ValueError(f"圧縮データの展開に失敗しました: {exc}") from exc

    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"JSONの解析に失敗しました: {exc}") from exc

    return normalize_config(parsed)


def resolve_papers_dir(
    config: Dict[str, Any],
    default_dir: Path = Path("papers"),
) -> Path:
    """Resolve the Markdown output directory from config (falling back to default_dir)."""
    raw_dir = str((config.get("output") or {}).get("papers_dir") or "").strip()
    if not raw_dir:
        return Path(default_dir)
    return Path(raw_dir).expanduser()
