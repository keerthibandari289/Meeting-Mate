import html
import os
from pathlib import Path
import smtplib
from email.message import EmailMessage
from urllib.parse import quote

from dotenv import load_dotenv

from app.groq_client import redact_secrets

DEFAULT_SMTP_HOST = "smtp.gmail.com"
DEFAULT_SMTP_PORT = 587
DEFAULT_FRONTEND_PUBLIC_URL = "http://localhost:5173"

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_ENV_PATH = _BACKEND_DIR / ".env"
try:
    _LAST_ENV_MTIME_NS: int | None = _ENV_PATH.stat().st_mtime_ns if _ENV_PATH.is_file() else None
except OSError:
    _LAST_ENV_MTIME_NS = None


class EmailDeliveryError(RuntimeError):
    """Raised when transactional email configuration or SMTP delivery fails."""


def _refresh_dotenv_if_modified() -> None:
    """Reload backend/.env when modified on disk so live SMTP config changes take effect immediately."""
    global _LAST_ENV_MTIME_NS
    try:
        current_mtime = _ENV_PATH.stat().st_mtime_ns if _ENV_PATH.is_file() else None
    except OSError:
        return
    if current_mtime is not None and current_mtime != _LAST_ENV_MTIME_NS:
        load_dotenv(_ENV_PATH, override=True)
        _LAST_ENV_MTIME_NS = current_mtime


def _env_value(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def get_frontend_public_url() -> str:
    _refresh_dotenv_if_modified()
    raw = _env_value("FRONTEND_PUBLIC_URL", DEFAULT_FRONTEND_PUBLIC_URL)
    return (raw or DEFAULT_FRONTEND_PUBLIC_URL).rstrip("/")


def build_password_reset_url(reset_token: str) -> str:
    base_url = get_frontend_public_url()
    encoded_token = quote(reset_token, safe="")
    return f"{base_url}/reset-password?token={encoded_token}"


def _get_smtp_settings() -> dict:
    _refresh_dotenv_if_modified()
    host = _env_value("SMTP_HOST", DEFAULT_SMTP_HOST) or DEFAULT_SMTP_HOST
    raw_port = _env_value("SMTP_PORT", str(DEFAULT_SMTP_PORT))
    try:
        port = int(raw_port)
    except ValueError as error:
        raise EmailDeliveryError("SMTP_PORT must be a valid integer port number.") from error

    username = _env_value("SMTP_USERNAME") or _env_value("SMTP_EMAIL")
    password = _env_value("SMTP_PASSWORD") or _env_value("SMTP_APP_PASSWORD")
    email_from = _env_value("EMAIL_FROM") or (f"Meeting Mate <{username}>" if username else "")

    if not username or not password:
        raise EmailDeliveryError(
            "Email service is not configured. Set SMTP_USERNAME and SMTP_PASSWORD in backend/.env."
        )

    return {
        "host": host,
        "port": port,
        "username": username,
        "password": password,
        "email_from": email_from or username,
    }


def build_password_reset_email(
    recipient_email: str,
    reset_url: str,
    recipient_name: str | None = None,
    expiry_minutes: int = 15,
    email_from: str = "Meeting Mate <noreply@meetingmate.local>",
) -> EmailMessage:
    """Create a multipart plain-text + HTML email with Meeting Mate branding and reset button."""

    greeting_name = html.escape(recipient_name.strip()) if recipient_name and recipient_name.strip() else "there"
    plain_greeting_name = recipient_name.strip() if recipient_name and recipient_name.strip() else "there"
    safe_url = html.escape(reset_url, quote=True)

    subject = "Reset your Meeting Mate password"

    text_body = (
        f"Hi {plain_greeting_name},\n\n"
        "We received a request to reset your Meeting Mate account password.\n"
        f"Open the link below to set a new password (this link expires in {expiry_minutes} minutes):\n\n"
        f"{reset_url}\n\n"
        "For your security, this reset link can only be used once.\n"
        "If you did not request a password reset, you can safely ignore this email — your password will remain unchanged.\n\n"
        "— Meeting Mate Security Team\n"
    )

    html_body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(subject)}</title>
</head>
<body style="margin:0;padding:0;background-color:#070B1A;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#E2E8F0;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#070B1A;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background-color:#0F172A;border:1px solid #1E293B;border-radius:16px;overflow:hidden;">
          <tr>
            <td style="padding:28px 32px 20px 32px;border-bottom:1px solid #1E293B;background:linear-gradient(135deg,#0F172A 0%,#131C38 100%);">
              <div style="font-size:20px;font-weight:700;letter-spacing:-0.02em;color:#FFFFFF;">
                <span style="color:#22D3EE;">Meeting</span> Mate
              </div>
              <div style="margin-top:4px;font-size:12px;color:#94A3B8;">
                AI Meeting Workspace &bull; Account Security
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:28px 32px;">
              <h1 style="margin:0 0 12px 0;font-size:20px;font-weight:600;color:#FFFFFF;">
                Reset your password
              </h1>
              <p style="margin:0 0 16px 0;font-size:14px;line-height:1.6;color:#CBD5E1;">
                Hi {greeting_name}, we received a request to reset the password for your Meeting Mate account.
              </p>
              <p style="margin:0 0 24px 0;font-size:14px;line-height:1.6;color:#CBD5E1;">
                Click the button below to choose a new password. This link is valid for <strong>{expiry_minutes} minutes</strong> and can only be used once.
              </p>
              <table role="presentation" cellspacing="0" cellpadding="0" style="margin:0 0 24px 0;">
                <tr>
                  <td align="center" style="border-radius:10px;background-color:#06B6D4;">
                    <a href="{safe_url}" target="_blank" rel="noopener noreferrer"
                       style="display:inline-block;padding:12px 24px;font-size:14px;font-weight:600;color:#06121F;text-decoration:none;border-radius:10px;">
                      Reset Password
                    </a>
                  </td>
                </tr>
              </table>
              <p style="margin:0 0 8px 0;font-size:12px;color:#94A3B8;">
                If the button does not work, copy and paste this link into your browser:
              </p>
              <p style="margin:0 0 20px 0;font-size:12px;line-height:1.5;word-break:break-all;color:#38BDF8;">
                <a href="{safe_url}" style="color:#38BDF8;text-decoration:underline;">{safe_url}</a>
              </p>
              <div style="padding:12px 14px;border-radius:10px;background-color:#0B1224;border:1px solid #1E293B;font-size:12px;line-height:1.5;color:#94A3B8;">
                If you did not request a password reset, you can safely ignore this email. Your password will not be changed.
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:16px 32px;border-top:1px solid #1E293B;font-size:11px;color:#64748B;text-align:center;">
              Meeting Mate &bull; Automated Security Notification
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = email_from
    msg["To"] = recipient_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    return msg


def _sanitize_smtp_error(
    error: Exception,
    settings: dict,
    recipient_email: str | None = None,
    reset_url: str | None = None,
) -> str:
    text = redact_secrets(str(error) or type(error).__name__)
    for sensitive in (
        settings.get("password"),
        settings.get("username"),
        recipient_email,
        reset_url,
    ):
        if sensitive:
            text = text.replace(sensitive, "[REDACTED]")
    return text


def send_password_reset_email(
    recipient_email: str,
    reset_url: str,
    recipient_name: str | None = None,
    expiry_minutes: int = 15,
) -> None:
    """Deliver a password reset link email over Gmail SMTP (STARTTLS on 587 or SSL on 465)."""

    settings = _get_smtp_settings()
    msg = build_password_reset_email(
        recipient_email=recipient_email,
        reset_url=reset_url,
        recipient_name=recipient_name,
        expiry_minutes=expiry_minutes,
        email_from=settings["email_from"],
    )

    try:
        if settings["port"] == 465:
            with smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15) as server:
                server.ehlo()
                server.login(settings["username"], settings["password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings["host"], settings["port"], timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(settings["username"], settings["password"])
                server.send_message(msg)
    except Exception as error:
        safe_detail = _sanitize_smtp_error(
            error,
            settings,
            recipient_email=recipient_email,
            reset_url=reset_url,
        )
        raise EmailDeliveryError(f"Failed to send password reset email: {safe_detail}") from error
