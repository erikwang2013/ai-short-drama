# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Email delivery: console by default, SMTP when configured, CaptureMailer for tests."""

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Message:
    to: str
    subject: str
    html: str


class Mailer(Protocol):
    def send(self, to: str, subject: str, html: str) -> None: ...


class MailDeliveryError(RuntimeError):
    """SMTP delivery failed; callers must surface/compensate instead of pretending success."""


class ConsoleMailer:
    """Development backend: logs the subject instead of sending the body."""

    def send(self, to: str, subject: str, html: str) -> None:
        # Never log the body: verification/reset links embed secret tokens.
        logger.info("email to=%s subject=%s", to, subject)


class SMTPMailer:
    """Deliver mail over SMTP; failures are logged without exposing tokens."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str,
        password: str,
        sender: str,
        starttls: bool = True,
        timeout_s: int = 10,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.sender = sender
        self.starttls = starttls
        self.timeout_s = timeout_s

    def send(self, to: str, subject: str, html: str) -> None:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = to
        message["Subject"] = subject
        message.set_content(html, subtype="html")
        try:
            with smtplib.SMTP(self.host, self.port, timeout=self.timeout_s) as client:
                client.ehlo()
                if self.starttls:
                    client.starttls(context=ssl.create_default_context())
                    client.ehlo()
                if self.username:
                    client.login(self.username, self.password)
                client.send_message(message)
        except (OSError, smtplib.SMTPException, ValueError) as exc:
            logger.error(
                "email delivery failed to=%s subject=%s error=%s",
                to,
                subject,
                type(exc).__name__,
            )
            raise MailDeliveryError("email delivery failed") from exc


class CaptureMailer:
    """In-memory backend for tests: records every message in send order."""

    def __init__(self) -> None:
        self.sent: list[Message] = []

    def send(self, to: str, subject: str, html: str) -> None:
        self.sent.append(Message(to=to, subject=subject, html=html))

    def clear(self) -> None:
        self.sent.clear()


_default_mailer: Mailer = ConsoleMailer()
_override: Mailer | None = None


def _configured_mailer() -> Mailer:
    try:
        from app.core.config import get_settings

        settings = get_settings()
    except Exception:
        return _default_mailer
    host = settings.SMTP_HOST.strip()
    if not host:
        return _default_mailer
    return SMTPMailer(
        host=host,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USER,
        password=settings.SMTP_PASSWORD,
        sender=settings.SMTP_FROM,
        starttls=settings.SMTP_STARTTLS,
        timeout_s=settings.SMTP_TIMEOUT_S,
    )


def get_mailer() -> Mailer:
    if _override is not None:
        return _override
    return _configured_mailer()


def set_mailer(mailer: Mailer | None) -> None:
    """Install a test/alternate backend; pass None to restore the console default."""
    global _override
    _override = mailer
