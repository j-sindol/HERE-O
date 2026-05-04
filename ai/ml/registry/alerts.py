"""S3/SQLite 임계 알림 (decisions/07 §10 O3 대응).

Slack webhook + email (env 미설정 시 noop+warn).
실 webhook 발급/SMTP credential 등록은 별도 인프라 task.
"""
from __future__ import annotations

import logging
import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Callable, Iterable

logger = logging.getLogger(__name__)


@dataclass
class Alert:
    level: str  # "warning" | "critical"
    title: str
    message: str


HttpPoster = Callable[..., object]
SmtpSender = Callable[[EmailMessage], None]


def _default_http_post(url: str, json: dict, timeout: float):
    import json as _json
    import urllib.request as urlreq

    data = _json.dumps(json).encode("utf-8")
    req = urlreq.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    return urlreq.urlopen(req, timeout=timeout)  # noqa: S310 — webhook URL trusted


def _default_smtp_send(msg: EmailMessage) -> None:
    host = os.getenv("SMTP_HOST")
    if not host:
        raise RuntimeError("SMTP_HOST not set")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASS")
    with smtplib.SMTP(host, port) as s:
        s.starttls()
        if user:
            s.login(user, password or "")
        s.send_message(msg)


def send_slack(
    alert: Alert,
    *,
    webhook_url: str | None = None,
    poster: HttpPoster = _default_http_post,
    timeout: float = 5.0,
) -> str:
    """Slack webhook 으로 alert 전송. webhook 미설정 시 noop+warn."""
    url = webhook_url or os.getenv("SLACK_WEBHOOK_URL")
    if not url:
        logger.warning(
            "SLACK_WEBHOOK_URL not set — slack alert skipped (%s)", alert.title
        )
        return "skipped"
    payload = {
        "text": f"*[{alert.level.upper()}] {alert.title}*\n{alert.message}"
    }
    try:
        poster(url, json=payload, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 — alert 실패가 cron 전체 막지 않음
        logger.exception("slack alert failed: %s", exc)
        return "failed"
    return "sent"


def send_email(
    alert: Alert,
    *,
    to_addrs: Iterable[str] | None = None,
    sender: SmtpSender = _default_smtp_send,
) -> str:
    addrs = (
        list(to_addrs)
        if to_addrs
        else [
            a.strip()
            for a in (os.getenv("ALERT_EMAIL_TO") or "").split(",")
            if a.strip()
        ]
    )
    if not addrs:
        logger.warning(
            "ALERT_EMAIL_TO not set — email alert skipped (%s)", alert.title
        )
        return "skipped"
    msg = EmailMessage()
    msg["Subject"] = f"[{alert.level.upper()}] {alert.title}"
    msg["From"] = os.getenv("ALERT_EMAIL_FROM", "mlflow-alerts@hereo.local")
    msg["To"] = ", ".join(addrs)
    msg.set_content(alert.message)
    try:
        sender(msg)
    except Exception as exc:  # noqa: BLE001
        logger.exception("email alert failed: %s", exc)
        return "failed"
    return "sent"


def check_thresholds(
    s3_size_gb: float | None,
    sqlite_size_mb: float | None,
    *,
    s3_threshold_gb: float = 50.0,
    sqlite_threshold_mb: float = 1024.0,
) -> list[Alert]:
    out: list[Alert] = []
    if s3_size_gb is not None and s3_size_gb >= s3_threshold_gb:
        out.append(
            Alert(
                level="warning",
                title=f"MLflow S3 size {s3_size_gb:.1f}GB >= {s3_threshold_gb}GB",
                message=(
                    f"S3 artifact bucket reached {s3_size_gb:.1f} GB "
                    f"(threshold {s3_threshold_gb} GB). "
                    "Weekly cleanup cron will archive oldest 30%. "
                    "Check scripts/mlflow_cleanup.py logs."
                ),
            )
        )
    if sqlite_size_mb is not None and sqlite_size_mb >= sqlite_threshold_mb:
        out.append(
            Alert(
                level="warning",
                title=(
                    f"MLflow SQLite size {sqlite_size_mb:.1f}MB "
                    f">= {sqlite_threshold_mb}MB"
                ),
                message=(
                    f"MLflow EC2 SQLite reached {sqlite_size_mb:.1f} MB "
                    f"(threshold {sqlite_threshold_mb} MB). "
                    "Monthly export+truncate scheduled."
                ),
            )
        )
    return out


def fan_out(alerts: Iterable[Alert]) -> list[dict[str, str]]:
    """Slack + email 양쪽으로 fan-out."""
    results: list[dict[str, str]] = []
    for a in alerts:
        results.append(
            {
                "alert": a.title,
                "slack": send_slack(a),
                "email": send_email(a),
            }
        )
    return results
