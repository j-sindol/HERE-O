"""alerts.py — Slack/email noop fallback + threshold check."""
from __future__ import annotations

from email.message import EmailMessage

from ml.registry import alerts as alerts_mod
from ml.registry.alerts import (
    Alert,
    check_thresholds,
    send_email,
    send_slack,
)


class TestThresholds:
    def test_no_alert_below_threshold(self):
        out = check_thresholds(
            s3_size_gb=10.0,
            sqlite_size_mb=200.0,
            s3_threshold_gb=50.0,
            sqlite_threshold_mb=1024.0,
        )
        assert out == []

    def test_s3_threshold_breach(self):
        out = check_thresholds(s3_size_gb=51.5, sqlite_size_mb=None)
        assert len(out) == 1
        assert "S3" in out[0].title

    def test_sqlite_threshold_breach(self):
        out = check_thresholds(s3_size_gb=None, sqlite_size_mb=2048)
        assert len(out) == 1
        assert "SQLite" in out[0].title

    def test_both_breach(self):
        out = check_thresholds(s3_size_gb=60, sqlite_size_mb=2000)
        assert len(out) == 2


class TestSlack:
    def test_skipped_when_no_webhook(self, monkeypatch):
        monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
        result = send_slack(Alert("warning", "x", "y"))
        assert result == "skipped"

    def test_posts_when_webhook_set(self, monkeypatch):
        monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://example.invalid/hook")
        captured: dict = {}

        def fake_poster(url, json, timeout):
            captured["url"] = url
            captured["json"] = json
            return None

        result = send_slack(Alert("warning", "T", "M"), poster=fake_poster)
        assert result == "sent"
        assert captured["url"] == "https://example.invalid/hook"
        assert "T" in captured["json"]["text"]
        assert "M" in captured["json"]["text"]

    def test_failure_returns_failed_not_raises(self, monkeypatch):
        monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://example.invalid/hook")

        def boom(url, json, timeout):
            raise RuntimeError("network down")

        result = send_slack(Alert("critical", "T", "M"), poster=boom)
        assert result == "failed"


class TestEmail:
    def test_skipped_when_no_to(self, monkeypatch):
        monkeypatch.delenv("ALERT_EMAIL_TO", raising=False)
        result = send_email(Alert("warning", "x", "y"))
        assert result == "skipped"

    def test_sends_when_to_set(self, monkeypatch):
        monkeypatch.setenv("ALERT_EMAIL_TO", "foo@example.com,bar@example.com")
        captured: dict = {}

        def fake_send(msg: EmailMessage):
            captured["msg"] = msg

        result = send_email(Alert("warning", "T", "M"), sender=fake_send)
        assert result == "sent"
        assert "foo@example.com" in captured["msg"]["To"]
        assert "bar@example.com" in captured["msg"]["To"]

    def test_failure_returns_failed_not_raises(self, monkeypatch):
        monkeypatch.setenv("ALERT_EMAIL_TO", "foo@example.com")

        def boom(msg):
            raise RuntimeError("smtp refused")

        result = send_email(Alert("warning", "T", "M"), sender=boom)
        assert result == "failed"


def test_fan_out_skips_both_when_no_env(monkeypatch):
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("ALERT_EMAIL_TO", raising=False)
    out = alerts_mod.fan_out([Alert("warning", "T", "M")])
    assert out == [{"alert": "T", "slack": "skipped", "email": "skipped"}]
