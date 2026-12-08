"""Unit tests for src/notifier.py."""

from __future__ import annotations

from unittest.mock import MagicMock

from src.collector import Paper
from src.notifier import (
    build_notification_text,
    send_discord_notification,
    send_notifications,
    send_slack_notification,
)


def _sample_paper(score: int = 10, title: str = "Sample Paper") -> Paper:
    return Paper(
        openalex_id="https://openalex.org/W1",
        doi="https://doi.org/10.1000/sample",
        title=title,
        authors=["Alice"],
        publication_date="2026-12-08",
        venue="Nature",
        abstract="Abstract",
        matched_queries=["AI"],
        score=score,
    )


def test_build_notification_text_non_empty_and_empty() -> None:
    empty_msg = build_notification_text([], date_str="2026-12-08")
    assert "該当する新着論文はありませんでした" in empty_msg

    papers = [_sample_paper(score=12 - i, title=f"Paper {i}") for i in range(7)]
    msg = build_notification_text(papers, date_str="2026-12-08", max_items=3)
    assert "全 7 件（上位 3 件を表示）" in msg
    assert "Paper 0" in msg
    assert "Paper 2" in msg
    assert "ほか 4 件" in msg


def test_send_discord_and_slack_notifications() -> None:
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    session = MagicMock()
    session.post.return_value = resp

    papers = [_sample_paper()]
    assert send_discord_notification(
        "https://discord.com/api/webhooks/test", papers, session=session
    ) is True
    assert send_slack_notification(
        "https://hooks.slack.com/services/test", papers, session=session
    ) is True
    assert session.post.call_count == 2


def test_send_notifications_skips_when_empty_and_notify_on_empty_false() -> None:
    config = {
        "notifications": {
            "discord_webhook_url": "https://discord.com/api/webhooks/test",
            "slack_webhook_url": "https://hooks.slack.com/services/test",
            "max_items": 5,
            "notify_on_empty": False,
        }
    }
    session = MagicMock()
    res = send_notifications(config, [], session=session)
    assert res == {"discord": False, "slack": False}
    assert session.post.call_count == 0


def test_send_notifications_handles_network_error_gracefully() -> None:
    session = MagicMock()
    session.post.side_effect = RuntimeError("network down")
    assert send_discord_notification(
        "https://discord.com/api/webhooks/test", [_sample_paper()], session=session
    ) is False
