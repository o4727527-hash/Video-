"""Email notifications sent through Gmail SMTP (STARTTLS on port 587).

Success, failure and rate-limit-warning messages are rendered as safe HTML:
every user-supplied value is escaped with :mod:`html` before being embedded.
Missing credentials produce a logged warning and ``False``; SMTP exceptions
are logged and never propagate to the pipeline.
"""

from __future__ import annotations

import html
import logging
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)

_SMTP_HOST = "smtp.gmail.com"
_SMTP_PORT = 587


def _esc(value: object) -> str:
    """HTML-escape an arbitrary value for safe inclusion in a message body.

    Args:
        value: Any stringifiable value from metadata or error output.

    Returns:
        Escaped text safe to insert into HTML markup.
    """
    return html.escape(str(value if value is not None else ""))


def _send_email(subject: str, html_body: str, to_email: str,
                app_password: str) -> bool:
    """Send an HTML email via Gmail SMTP with STARTTLS.

    Args:
        subject: Email subject line (already safe plain text).
        html_body: Escaped HTML body content.
        to_email: Recipient (and sender) Gmail address.
        app_password: Gmail app password (never logged).

    Returns:
        ``True`` when the message was accepted; ``False`` otherwise.
    """
    if not to_email or not app_password:
        logger.warning("Email credentials missing; notification skipped")
        return False

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = to_email
    message["To"] = to_email
    message.set_content(html_body, subtype="html")

    try:
        with smtplib.SMTP(_SMTP_HOST, _SMTP_PORT, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(to_email, app_password)
            smtp.send_message(message)
        logger.info("Email sent: %s", subject)
        return True
    except smtplib.SMTPAuthenticationError:
        logger.error("Gmail SMTP authentication failed; check app password")
        return False
    except Exception as exc:
        logger.exception("Failed to send email: %s", exc)
        return False


def send_success_email(video: dict, stats: dict, to_email: str,
                       app_password: str) -> bool:
    """Send the video-published success notification.

    Args:
        video: Metadata dict with ``title``, ``category``, ``youtube_url``.
        stats: Stats dict with ``duration_s`` and ``tokens``.
        to_email: Recipient Gmail address.
        app_password: Gmail app password.

    Returns:
        ``True`` when sent successfully.
    """
    title = _esc(video.get("title", "Untitled"))
    thumbnail = video.get("thumbnail_url", "")
    thumbnail_html = (
        f'<p><img src="{_esc(thumbnail)}" alt="thumbnail" '
        'style="max-width:480px;border-radius:8px"></p>'
        if thumbnail
        else ""
    )
    body = f"""
    <h2>Video published</h2>
    {thumbnail_html}
    <p><b>Title:</b> {title}</p>
    <p><b>Category:</b> {_esc(video.get('category', 'N/A'))}</p>
    <p><b>Duration:</b> {_esc(stats.get('duration_s', 0))}s</p>
    <p><b>Tokens used:</b> {_esc(stats.get('tokens', 0))}</p>
    <p><b>YouTube:</b>
      <a href="{_esc(video.get('youtube_url', '#'))}">Watch video</a>
    </p>
    """
    return _send_email(f"Video published: {video.get('title', '')}",
                       body, to_email, app_password)


def send_failure_email(video: dict, error: str, stage: str,
                        to_email: str, app_password: str) -> bool:
    """Send the pipeline-failure notification with error details.

    Args:
        video: Metadata dict (may be partial on early failures).
        error: Error message and traceback text.
        stage: Pipeline stage that failed.
        to_email: Recipient Gmail address.
        app_password: Gmail app password.

    Returns:
        ``True`` when sent successfully.
    """
    body = f"""
    <h2>Video pipeline failed</h2>
    <p><b>Title:</b> {_esc(video.get('title', 'Unknown'))}</p>
    <p><b>Failed at stage:</b> {_esc(stage)}</p>
    <p><b>Error details:</b></p>
    <pre style="background:#f4f4f4;padding:12px;white-space:pre-wrap;
        font-size:12px">{_esc(error)}</pre>
    """
    return _send_email(
        f"Video failed at {stage}: {video.get('title', '')}",
        body, to_email, app_password,
    )


def send_rate_limit_warning(to_email: str, app_password: str,
                            message: str = "") -> bool:
    """Send a warning when an LLM provider rate limit forced a fallback.

    Args:
        to_email: Recipient Gmail address.
        app_password: Gmail app password.
        message: Optional provider-specific detail to include.

    Returns:
        ``True`` when sent successfully.
    """
    detail = f"<p><b>Detail:</b></p><pre>{_esc(message)}</pre>" if message else ""
    body = f"""
    <h2>Rate limit hit - provider fallback used</h2>
    <p>An LLM provider returned a rate-limit response; the pipeline
    fell back to the next available provider and continued.</p>
    {detail}
    """
    return _send_email("Rate limit hit - fallback used",
                       body, to_email, app_password)
