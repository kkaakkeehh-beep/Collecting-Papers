"""Headless CLI for scheduled automatic paper collection.

Usage:
    python auto_collect.py
    python auto_collect.py --days 14 --dry-run
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path
from typing import List, Optional

from src.collector import (
    DEFAULT_COLLECTED_IDS_PATH,
    DEFAULT_PAPERS_DIR,
    collect_papers,
    generate_markdown,
    save_markdown,
)
from src.config_manager import (
    DEFAULT_EXAMPLE_PATH,
    DEFAULT_LOCAL_PATH,
    load_config,
    resolve_papers_dir,
)
from src.notifier import send_notifications


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collecting Papers - ヘッドレス自動論文収集 CLI",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="設定YAMLのパス（未指定時は config.local.yaml → config.example.yaml の順で読み込み）",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="取得対象期間（直近N日間）を一時的に上書き",
    )
    parser.add_argument(
        "--papers-dir",
        type=Path,
        default=None,
        help="Markdown レポートの出力ディレクトリ（未指定時は設定の output.papers_dir または papers）",
    )
    parser.add_argument(
        "--collected-ids",
        type=Path,
        default=DEFAULT_COLLECTED_IDS_PATH,
        help="既読論文IDの保存先JSON（デフォルト: data/collected_ids.json）",
    )
    parser.add_argument(
        "--include-collected",
        action="store_true",
        help="既読（収集済み）論文も除外せずに取得する",
    )
    parser.add_argument(
        "--no-save-ids",
        action="store_true",
        help="今回取得した論文IDを既読履歴に記録しない",
    )
    parser.add_argument(
        "--no-notify",
        action="store_true",
        help="Discord / Slack Webhook 通知をスキップする",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="ファイル保存・既読更新・通知を行わず収集結果のみ標準出力に表示する",
    )
    return parser


def run_auto_collect(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.config is not None:
        config, source = load_config(local_path=args.config, example_path=args.config)
    else:
        config, source = load_config(
            local_path=DEFAULT_LOCAL_PATH,
            example_path=DEFAULT_EXAMPLE_PATH,
        )

    if args.days is not None:
        config["fetch"]["days_back"] = max(1, min(365, args.days))

    print(
        f"[Collecting Papers] 設定ソース: {source} | 対象期間: 直近 {config['fetch']['days_back']} 日間"
    )

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    save_ids = (not args.no_save_ids) and (not args.dry_run)

    papers, stats = collect_papers(
        config=config,
        exclude_collected=not args.include_collected,
        collected_ids_path=args.collected_ids,
        gemini_api_key=gemini_key,
        save_new_ids=save_ids,
    )

    for err in stats.get("errors") or []:
        print(f"[WARN] {err}", file=sys.stderr)

    # If all enabled queries failed (e.g., offline), return non-zero so Task Scheduler retries
    if (
        stats["queries_run"] > 0
        and stats["raw_fetched"] == 0
        and len(stats["errors"]) >= stats["queries_run"]
    ):
        print(
            "[ERROR] すべてのクエリ取得に失敗しました（オフライン等の可能性があります）。",
            file=sys.stderr,
        )
        return 1

    print(
        f"[Collecting Papers] 完了: 表示 {stats['returned']} 件 "
        f"(生取得 {stats['raw_fetched']} / 重複除外後 {stats['after_dedup']} / "
        f"既読除外 {stats['excluded_collected']} / ノイズ除外 {stats['excluded_noise']})"
    )

    today_str = date.today().isoformat()
    md_text = generate_markdown(papers, date_str=today_str)

    if args.dry_run:
        print("[DRY RUN] ファイル保存・既読更新・通知をスキップしました。")
        for idx, paper in enumerate(papers[:5], start=1):
            print(f"  {idx}. [{paper.score}pt] {paper.title} ({paper.venue})")
        return 0

    target_papers_dir = (
        args.papers_dir
        if args.papers_dir is not None
        else resolve_papers_dir(config, DEFAULT_PAPERS_DIR)
    )
    saved_path = save_markdown(md_text, papers_dir=target_papers_dir, date_str=today_str)
    print(f"[Collecting Papers] Markdown 保存完了: {saved_path}")

    if not args.no_notify:
        notif_results = send_notifications(config=config, papers=papers, date_str=today_str)
        sent_channels = [ch for ch, ok in notif_results.items() if ok]
        if sent_channels:
            print(f"[Collecting Papers] 通知送信完了: {', '.join(sent_channels)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(run_auto_collect())
