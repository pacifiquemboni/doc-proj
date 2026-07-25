"""
EmailService — renders email templates and dispatches messages.

Delivery is controlled by EMAIL_ENABLED in .env:
  EMAIL_ENABLED=false  → emails are logged to the console only (default, safe for dev)
  EMAIL_ENABLED=true   → emails are sent over SMTP using the settings below

Required .env keys when EMAIL_ENABLED=true:
  EMAIL_HOST           SMTP hostname   (e.g. smtp.gmail.com)
  EMAIL_PORT           SMTP port       (587 for STARTTLS, 465 for SSL)
  EMAIL_USE_STARTTLS   true/false      (true for port 587, false for port 465)
  EMAIL_USERNAME       SMTP username   (your full email address for Gmail)
  EMAIL_PASSWORD       SMTP password   (Gmail: use an App Password, not your real password)
  EMAIL_FROM_ADDRESS   Sender address  (e.g. noreply@yourdomain.com)
  EMAIL_FROM_NAME      Sender name     (e.g. DocSign)

Provider quick-reference
  Gmail         host=smtp.gmail.com        port=587  starttls=true
                → generate App Password at myaccount.google.com/apppasswords
  Outlook/365   host=smtp.office365.com    port=587  starttls=true
  SendGrid      host=smtp.sendgrid.net     port=587  starttls=true  user=apikey  pass=<API key>
  Mailgun       host=smtp.mailgun.org      port=587  starttls=true
  Mailtrap      host=sandbox.smtp.mailtrap.io port=587 starttls=true  (dev testing, no real delivery)
"""

import asyncio
import logging
import smtplib
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class EmailMessage:
    to: str
    subject: str
    html_body: str
    text_body: str


class EmailService:
    """
    Sends transactional emails for the signing workflow.

    All public methods are async to allow easy replacement with
    async SMTP/HTTP clients in production.
    """

    # ── Public send methods ───────────────────────────────────────────────────

    async def send_invitation(
        self,
        recipient_name: str,
        recipient_email: str,
        signing_url: str,
        session_title: str,
        session_message: Optional[str],
        expires_at,
    ) -> bool:
        """Send an invitation email with the signing link."""
        msg = self._invitation_email(
            recipient_name, recipient_email,
            signing_url, session_title, session_message, expires_at,
        )
        return await self._send(msg)

    async def send_reminder(
        self,
        recipient_name: str,
        recipient_email: str,
        signing_url: str,
        session_title: str,
    ) -> bool:
        """Resend the signing link as a reminder."""
        msg = self._reminder_email(
            recipient_name, recipient_email, signing_url, session_title
        )
        return await self._send(msg)

    async def send_completion_notice(
        self,
        recipient_name: str,
        recipient_email: str,
        session_title: str,
    ) -> bool:
        """Notify a participant that the document has been fully signed."""
        msg = self._completion_email(recipient_name, recipient_email, session_title)
        return await self._send(msg)

    async def send_declined_notice(
        self,
        owner_email: str,
        decliner_name: str,
        session_title: str,
    ) -> bool:
        """Notify the document owner that a recipient declined to sign."""
        msg = self._declined_email(owner_email, decliner_name, session_title)
        return await self._send(msg)

    async def send_expiration_warning(
        self,
        recipient_name: str,
        recipient_email: str,
        session_title: str,
        hours_remaining: int,
    ) -> bool:
        """Warn a recipient that their session is about to expire."""
        msg = self._expiration_email(
            recipient_name, recipient_email, session_title, hours_remaining
        )
        return await self._send(msg)

    # ── Templates ─────────────────────────────────────────────────────────────

    @staticmethod
    def _invitation_email(
        name: str,
        email: str,
        signing_url: str,
        title: str,
        message: Optional[str],
        expires_at,
    ) -> EmailMessage:
        expiry_text = (
            f"This link expires on {expires_at.strftime('%B %d, %Y at %H:%M UTC')}."
            if expires_at else "This link does not expire."
        )
        custom = f"<p>{message}</p>" if message else ""
        html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:24px">
  <h2 style="color:#1e293b">You have been invited to sign a document</h2>
  <p>Hello {name},</p>
  <p>You have been requested to sign <strong>{title}</strong>.</p>
  {custom}
  <p style="margin:32px 0">
    <a href="{signing_url}"
       style="background:#4f46e5;color:#fff;padding:12px 24px;border-radius:6px;
              text-decoration:none;font-weight:bold">
      Review and Sign Document
    </a>
  </p>
  <p style="color:#64748b;font-size:13px">
    Or copy this link into your browser:<br>
    <code>{signing_url}</code>
  </p>
  <p style="color:#64748b;font-size:13px">{expiry_text}</p>
</body>
</html>"""
        text = (
            f"Hello {name},\n\nYou have been invited to sign \"{title}\".\n\n"
            f"Open this link to review and sign:\n{signing_url}\n\n{expiry_text}"
        )
        return EmailMessage(to=email, subject=f"Please sign: {title}", html_body=html, text_body=text)

    @staticmethod
    def _reminder_email(name: str, email: str, signing_url: str, title: str) -> EmailMessage:
        html = f"""<!DOCTYPE html>
<html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:24px">
  <h2>Reminder: Your signature is needed</h2>
  <p>Hello {name}, this is a friendly reminder to sign <strong>{title}</strong>.</p>
  <p><a href="{signing_url}" style="background:#4f46e5;color:#fff;padding:12px 24px;
     border-radius:6px;text-decoration:none;font-weight:bold">Sign Now</a></p>
</body></html>"""
        text = f"Hello {name},\n\nReminder to sign \"{title}\":\n{signing_url}"
        return EmailMessage(to=email, subject=f"Reminder: Please sign {title}", html_body=html, text_body=text)

    @staticmethod
    def _completion_email(name: str, email: str, title: str) -> EmailMessage:
        html = f"""<!DOCTYPE html>
<html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:24px">
  <h2 style="color:#16a34a">Document signed successfully</h2>
  <p>Hello {name}, <strong>{title}</strong> has been signed by all parties.</p>
  <p>The signed document is now available for download.</p>
</body></html>"""
        text = f"Hello {name},\n\n\"{title}\" has been signed by all parties."
        return EmailMessage(to=email, subject=f"Completed: {title}", html_body=html, text_body=text)

    @staticmethod
    def _declined_email(owner_email: str, decliner_name: str, title: str) -> EmailMessage:
        html = f"""<!DOCTYPE html>
<html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:24px">
  <h2 style="color:#dc2626">Signing declined</h2>
  <p><strong>{decliner_name}</strong> has declined to sign <strong>{title}</strong>.</p>
  <p>The signing session has been placed on hold. You may cancel the session or
     contact the recipient directly.</p>
</body></html>"""
        text = f"{decliner_name} declined to sign \"{title}\"."
        return EmailMessage(to=owner_email, subject=f"Declined: {title}", html_body=html, text_body=text)

    @staticmethod
    def _expiration_email(name: str, email: str, title: str, hours: int) -> EmailMessage:
        html = f"""<!DOCTYPE html>
<html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:24px">
  <h2 style="color:#d97706">Action required: link expiring soon</h2>
  <p>Hello {name}, your signing link for <strong>{title}</strong> expires in
     <strong>{hours} hours</strong>.</p>
</body></html>"""
        text = f"Hello {name},\n\nYour signing link for \"{title}\" expires in {hours} hours."
        return EmailMessage(
            to=email, subject=f"Action required: {title} expires in {hours}h",
            html_body=html, text_body=text,
        )

    @staticmethod
    def _build_password_reset_email(email: str, reset_url: str) -> EmailMessage:
        html = f"""<!DOCTYPE html>
<html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:24px">
  <h2>Reset your password</h2>
  <p>We received a request to reset your DocSign password.</p>
  <p style="margin:32px 0">
    <a href="{reset_url}" style="background:#4f46e5;color:#fff;padding:12px 24px;
       border-radius:6px;text-decoration:none;font-weight:bold">Reset Password</a>
  </p>
  <p style="color:#64748b;font-size:13px">This link expires in 1 hour. If you didn't request a reset, ignore this email.</p>
</body></html>"""
        text = f"Reset your DocSign password:\n{reset_url}\n\nExpires in 1 hour."
        return EmailMessage(to=email, subject="Reset your DocSign password", html_body=html, text_body=text)

    @staticmethod
    def _build_verification_email(email: str, verify_url: str) -> EmailMessage:
        html = f"""<!DOCTYPE html>
<html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:24px">
  <h2>Verify your email address</h2>
  <p>Click the button below to verify your DocSign account.</p>
  <p style="margin:32px 0">
    <a href="{verify_url}" style="background:#16a34a;color:#fff;padding:12px 24px;
       border-radius:6px;text-decoration:none;font-weight:bold">Verify Email</a>
  </p>
</body></html>"""
        text = f"Verify your DocSign email:\n{verify_url}"
        return EmailMessage(to=email, subject="Verify your DocSign email", html_body=html, text_body=text)

    # ── Delivery ──────────────────────────────────────────────────────────────

    async def _send(self, msg: EmailMessage) -> bool:
        """
        Dispatch an email message.

        When EMAIL_ENABLED=false (the default), the email is logged to the
        console and not sent — safe for local development.

        When EMAIL_ENABLED=true, the message is handed to _smtp_send() which
        runs smtplib in a thread pool so the async event loop is never blocked.
        """
        from app.core.config import settings

        if not settings.EMAIL_ENABLED:
            logger.info(
                "EMAIL (dev/log-only)  to=%s  subject=%r  "
                "[set EMAIL_ENABLED=true to send for real]",
                msg.to, msg.subject,
            )
            logger.debug("Email body:\n%s", msg.text_body)
            return True

        try:
            await asyncio.to_thread(self._smtp_send, msg)
            logger.info("EMAIL sent  to=%s  subject=%r", msg.to, msg.subject)
            return True
        except Exception as exc:
            logger.error("EMAIL failed  to=%s  subject=%r  error=%s", msg.to, msg.subject, exc)
            return False

    @staticmethod
    def _smtp_send(msg: EmailMessage) -> None:
        """
        Synchronous SMTP delivery — called inside asyncio.to_thread().

        Supports both STARTTLS (port 587, most providers) and implicit SSL
        (port 465) depending on EMAIL_USE_STARTTLS.
        """
        from app.core.config import settings

        from_header = f"{settings.EMAIL_FROM_NAME} <{settings.EMAIL_FROM_ADDRESS}>"

        mime = MIMEMultipart("alternative")
        mime["Subject"] = msg.subject
        mime["From"] = from_header
        mime["To"] = msg.to
        mime.attach(MIMEText(msg.text_body, "plain", "utf-8"))
        mime.attach(MIMEText(msg.html_body, "html", "utf-8"))

        if settings.EMAIL_USE_STARTTLS:
            with smtplib.SMTP(settings.EMAIL_HOST, settings.EMAIL_PORT, timeout=15) as conn:
                conn.ehlo()
                conn.starttls()
                conn.ehlo()
                if settings.EMAIL_USERNAME:
                    conn.login(settings.EMAIL_USERNAME, settings.EMAIL_PASSWORD)
                conn.sendmail(settings.EMAIL_FROM_ADDRESS, [msg.to], mime.as_string())
        else:
            with smtplib.SMTP_SSL(settings.EMAIL_HOST, settings.EMAIL_PORT, timeout=15) as conn:
                conn.ehlo()
                if settings.EMAIL_USERNAME:
                    conn.login(settings.EMAIL_USERNAME, settings.EMAIL_PASSWORD)
                conn.sendmail(settings.EMAIL_FROM_ADDRESS, [msg.to], mime.as_string())


_email_service = EmailService()
