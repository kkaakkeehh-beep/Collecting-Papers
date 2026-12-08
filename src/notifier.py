"""Webhook notification helpers for Discord and Slack."""

from __future__ import annotations

import logging
import os
from datetime import date
from typing import Any, Dict, List, Optional

import requests

from src.collector import Paper

logger = logging.getLogger(__name__)


def build_notification_text(
    papers: List[Paper],
    date_str: Optional[str] = None,
    max_items: int = 5,
) -> str:
    """Build a concise summary message for Discord / Slack notifications."""
    report_date = date_str or date.today().isoformat()
    if not papers:
        return f"📚 新着論文レポート ({report_date}): 該当する新着論文はありませんでした。"

    top_papers = papers[: max(1, max_items)]
    lines = [
        f"📚 **新着論文レポート ({report_date})** — 全 {len(papers)} 件（上位 {len(top_papers)} 件を表示）",
        "",
    ]
    for idx, paper in enumerate(top_papers, start=1):
        link = paper.doi_url or ""
        title_part = f"{paper.title}"
        lines.append(f"{idx}. [{paper.score}pt] {title_part}")
        meta = f"   掲載: {paper.venue or '不明'} | 公開日: {paper.publication_date or '不明'}"
        lines.append(meta)
        if link:
            lines.append(f"   {link}")
    if len(papers) > len(top_papers):
        lines.append("")
        lines.append(f"…ほか {len(papers) - len(top_papers)} 件（`papers/{report_date}.md` を参照）")

    # Discord message limit is 2000 chars; keep safely under limit.
    text = "\n".join(lines)
    if len(text) > 1900:
        text = text[:1890] + "\n...(省略)"
    return text


def send_discord_notification(
    webhook_url: str,
    papers: List[Paper],
    date_str: Optional[str] = None,
    max_items: int = 5,
    session: Optional[requests.Session] = None,
    timeout: int = 15,
) -> bool:
    """Send collected paper digest to a Discord Webhook URL."""
    if not webhook_url or not webhook_url.strip():
        return False
    content = build_notification_text(papers, date_str=date_str, max_items=max_items)
    client = session or requests.Session()
    try:
        resp = client.post(
            webhook_url.strip(),
            json={"content": content},
            timeout=timeout,
        )
        resp.raise_for_status()
        return True
    except Exception as exc:
        logger.warning("Discord webhook notification failed: %s", exc)
        return False


def send_slack_notification(
    webhook_url: str,
    papers: List[Paper],
    date_str: Optional[str] = None,
    max_items: int = 5,
    session: Optional[requests.Session] = None,
    timeout: int = 15,
) -> bool:
    """Send collected paper digest to a Slack Incoming Webhook URL."""
    if not webhook_url or not webhook_url.strip():
        return False
    text = build_notification_text(papers, date_str=date_str, max_items=max_items)
    client = session or requests.Session()
    try:
        resp = client.post(
            webhook_url.strip(),
            json={"text": text},
            timeout=timeout,
        )
        resp.raise_for_status()
        return True
    except Exception as exc:
        logger.warning("Slack webhook notification failed: %s", exc)
        return False


def send_notifications(
    config: Dict[str, Any],
    papers: List[Paper],
    date_str: Optional[str] = None,
    session: Optional[requests.Session] = None,
) -> Dict[str, bool]:
    """Send notifications to all configured channels (config or env vars)."""
    notif_cfg = config.get("notifications") or {}
    max_items = int(notif_cfg.get("max_items", 5))
    notify_on_empty = bool(notif_cfg.get("notify_on_empty", False))

    if not papers and not notify_on_empty:
        return {"discord": False, "slack": False}

    discord_url = (
        str(notif_cfg.get("discord_webhook_url") or "").strip()
        or os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    )
    slack_url = (
        str(notif_cfg.get("slack_webhook_url") or "").strip()
        or os.environ.get("SLACK_WEBHOOK_URL", "").strip()
    )

    results = {"discord": False, "slack": False}
    if discord_url:
        results["discord"] = send_discord_notification(
            discord_url,
            papers,
            date_str=date_str,
            max_items=max_items,
            session=session,
        )
    if slack_url:
        results["slack"] = send_slack_notification(
            slack_url,
            papers,
            date_str=date_str,
            max_items=max_items,
            session=session,
        )
    return results
