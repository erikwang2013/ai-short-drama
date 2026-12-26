# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Email delivery interface: console backend by default, CaptureMailer for tests."""

import logging
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Message:
    to: str
    subject: str
    html: str


class Mailer(Protocol):
    def send(self, to: str, subject: str, html: str) -> None: ...


class ConsoleMailer:
    """Development backend: logs the rendered email instead of sending it."""

    def send(self, to: str, subject: str, html: str) -> None:
        # Never log the body: verification/reset links embed secret tokens.
        logger.info("email to=%s subject=%s", to, subject)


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


def get_mailer() -> Mailer:
    return _override if _override is not None else _default_mailer


def set_mailer(mailer: Mailer | None) -> None:
    """Install a test/alternate backend; pass None to restore the console default."""
    global _override
    _override = mailer
