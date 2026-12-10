"""Best-effort failure notifications via Gmail SMTP.

Contract: this module must NEVER raise into the workflow. Every external call
is wrapped in try/except with a logged warning; missing credentials simply
skip the email.

Invoked by .github/workflows/vynix-notify.yml with INPUT_* environment
variables (workflow_call inputs mapped in the job step).
"""
from __future__ import annotations

import logging
import os
import sys
import pathlib as _pathlib
import smtplib
from datetime import datetime, timezone
from email.mime.text import MIMEText

# Allow direct execution: python scripts/utils/notifications.py (workflow entry)
sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))

from scripts.utils import config_loader as cfg

log = logging.getLogger("vynix.notify")

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465
SMTP_TIMEOUT = 30


def send_email(subject: str, body: str, to_email: str | None = None) -> bool:
    sender = os.getenv("NOTIFY_EMAIL", "").strip()
    password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    recipient = (to_email or sender).strip()
    if not sender or not password or not recipient:
        log.warning("Email credentials missing (NOTIFY_EMAIL / GMAIL_APP_PASSWORD); skipping notification")
        return False
    message = MIMEText(body, "plain", "utf-8")
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    try:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT) as server:
            server.login(sender, password)
            server.sendmail(sender, [recipient], message.as_string())
        log.info("Failure notification sent to %s", recipient)
        return True
    except Exception as exc:
        log.warning("Notification email failed (best effort, workflow continues): %s", exc)
        return False


def main() -> None:
    status = os.getenv("INPUT_STATUS", "failure")
    title = os.getenv("INPUT_TITLE", "Vynix Factory run")
    stage = os.getenv("INPUT_STAGE", "unknown")
    error_msg = os.getenv("INPUT_ERROR_MSG", "See workflow logs")
    youtube_url = os.getenv("INPUT_YOUTUBE_URL", "")
    now = datetime.now(timezone.utc).isoformat()

    body = (
        f"Vynix Factory notification\n"
        f"Status: {status}\n"
        f"Workflow: {title}\n"
        f"Stage: {stage}\n"
        f"Details: {error_msg}\n"
        f"YouTube URL: {youtube_url or 'n/a'}\n"
        f"Time (UTC): {now}\n"
    )
    send_email(f"[Vynix {status}] {title}", body)


if __name__ == "__main__":
    main()
