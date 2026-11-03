from __future__ import annotations

import logging
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from html import escape

from app.config import settings
from app.utils.redis_service import RESET_TTL_SECONDS

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 10
RETRY_DELAYS_SECONDS = (0, 2, 5)  # 3 attempts max in case of transient error


class MailerError(Exception):
    """Sending error (definitive, or transitory after exhausting retries)."""


# --------------------------------------------------------------------------- #
# Transport SMTP
# --------------------------------------------------------------------------- #

def _connect() -> smtplib.SMTP:
    ctx = ssl.create_default_context()  # verifies the server certificate
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2

    if settings.smtp_security == "ssl":  # implicit TLS (port 465)
        client: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port,
            timeout=SMTP_TIMEOUT_SECONDS, context=ctx,
        )
    else:
        client = smtplib.SMTP(
            settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_SECONDS,
        )
    try:
        if settings.smtp_security == "starttls":  # TLS after negotiation (port 587)
            client.starttls(context=ctx)
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password.get_secret_value())
    except Exception:
        client.close()
        raise
    return client


def _send(msg: EmailMessage) -> None:
    last_error: Exception | None = None

    for attempt, delay in enumerate(RETRY_DELAYS_SECONDS, start=1):
        if delay:
            time.sleep(delay)
        try:
            with _connect() as client:
                client.send_message(msg)
            return
        except smtplib.SMTPResponseException as exc:
            # 4xx = temporary (greylisting, quota...); 5xx (don't 535 auth) = definitive
            if not 400 <= exc.smtp_code < 500:
                raise MailerError(f"SMTP {exc.smtp_code}") from exc
            last_error = exc
        except smtplib.SMTPServerDisconnected as exc:
            last_error = exc
        except smtplib.SMTPException as exc:  # ex. recipient refused: no need to retry
            # SMTPRecipientsRefused contains the addresses: we keep only the name
            detail = "" if isinstance(exc, smtplib.SMTPRecipientsRefused) else f": {exc}"
            raise MailerError(f"{type(exc).__name__}{detail}") from exc
        except ssl.SSLCertVerificationError as exc:
            raise MailerError("TLS certificate verification failed") from exc
        except OSError as exc:  # DNS, connection refused, timeout…
            last_error = exc

        logger.warning("SMTP attempt %d/%d failed: %s",
                       attempt, len(RETRY_DELAYS_SECONDS), type(last_error).__name__)

    raise MailerError("SMTP unavailable after retries") from last_error


# --------------------------------------------------------------------------- #
# Message construction
# --------------------------------------------------------------------------- #

def _build(to: str, subject: str, text: str, html: str) -> EmailMessage:
    msg = EmailMessage()  # refuse CRLF in headers
    msg["From"] = formataddr((settings.mail_from_name, settings.mail_from))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = make_msgid(domain=settings.mail_from.rpartition("@")[2])
    msg["Auto-Submitted"] = "auto-generated"
    msg["X-Auto-Response-Suppress"] = "All"
    msg.set_content(text)  # text version
    msg.add_alternative(html, subtype="html")  # HTML version
    return msg


def _render_html(
        title: str,
        paragraphs: list[str],
        cta: tuple[str, str] | None = None,
        footer: str = "",
) -> str:
    body = "".join(f'<p style="margin:0 0 16px">{escape(p)}</p>' for p in paragraphs)

    button = ""
    if cta:
        label, url = cta
        u = escape(url, quote=True)
        button = (
            '<p style="margin:24px 0">'
            f'<a href="{u}" style="background:#2563eb;color:#ffffff;padding:12px 20px;'
            f'border-radius:6px;text-decoration:none;display:inline-block">{escape(label)}</a></p>'
            '<p style="margin:0 0 16px;font-size:13px;color:#555">'
            'If the button does not work, copy this link into your browser:<br>'
            f'<a href="{u}" style="color:#2563eb;word-break:break-all">{u}</a></p>'
        )

    foot = (
        f'<p style="margin:24px 0 0;font-size:13px;color:#555">{escape(footer)}</p>'
        if footer else ""
    )

    return (
        '<!doctype html><html lang="fr"><body style="margin:0;padding:24px;background:#f4f4f5;'
        'font-family:Arial,Helvetica,sans-serif;color:#111">'
        '<div style="max-width:520px;margin:0 auto;background:#ffffff;padding:32px;'
        'border-radius:8px">'
        f'<h1 style="margin:0 0 24px;font-size:20px">{escape(title)}</h1>'
        f"{body}{button}{foot}"
        "</div></body></html>"
    )


def _mask(address: str) -> str:
    local, _, domain = address.partition("@")
    return f"{local[:1]}***@{domain}"


def _deliver(to: str, subject: str, text: str, html: str) -> bool:
    try:
        _send(_build(to, subject, text, html))
        logger.info("Email sent to %s (%s)", _mask(to), subject)
        return True
    except MailerError as exc:
        logger.error("Email to %s failed (%s): %s", _mask(to), subject, exc)
    except Exception:
        logger.exception("Unexpected error while sending email to %s", _mask(to))
    return False


# --------------------------------------------------------------------------- #
# Emails
# --------------------------------------------------------------------------- #

def send_password_reset(to: str, link: str) -> bool:
    app = settings.app_name
    minutes = RESET_TTL_SECONDS // 60

    intro = f"You have requested the reset of your {app} password."
    validity = (
        f"This link is valid for {minutes} minutes and can only be used once."
    )
    ignore = (
        "If you did not request this, ignore this email : "
        "your password will not be changed."
    )

    text = f"Hello,\n\n{intro}\n{validity}\n\nReset my password:\n{link}\n\n{ignore}\n"
    html = _render_html(
        "Password reset",
        [intro, validity],
        cta=("Choose a new password", link),
        footer=ignore,
    )
    return _deliver(to, f"{app} : password reset", text, html)


def send_password_changed(to: str) -> bool:
    app = settings.app_name
    reset_url = f"{settings.frontend_url}/forgot-password"

    intro = f"Your {app} password has been changed."
    warning = (
        "If you did not request this, reset your password immediately via the "
        "« Forgot password » page."
    )

    text = f"Hello,\n\n{intro}\n\n{warning}\n{reset_url}\n"
    html = _render_html(
        "Password changed",
        [intro, warning],
        cta=("Choose a new password", reset_url),
    )
    return _deliver(to, f"{app} : password changed", text, html)
