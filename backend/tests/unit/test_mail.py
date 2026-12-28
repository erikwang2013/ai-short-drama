# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for the SMTP mailer adapter."""

import logging
import smtplib
from email.message import EmailMessage

import pytest

from app.core.mail import MailDeliveryError, SMTPMailer


class _FakeSMTP:
    instances: list["_FakeSMTP"] = []

    def __init__(self, host: str, port: int, timeout: int) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.ehlo_count = 0
        self.tls = False
        self.login_args: tuple[str, str] | None = None
        self.message: EmailMessage | None = None
        _FakeSMTP.instances.append(self)

    def __enter__(self) -> "_FakeSMTP":
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def ehlo(self) -> None:
        self.ehlo_count += 1

    def starttls(self, context: object) -> None:
        assert context is not None
        self.tls = True

    def login(self, username: str, password: str) -> None:
        self.login_args = (username, password)

    def send_message(self, message: EmailMessage) -> None:
        self.message = message


def test_smtp_mailer_sends_html_with_tls_and_login(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _FakeSMTP.instances.clear()
    monkeypatch.setattr(smtplib, "SMTP", _FakeSMTP)
    mailer = SMTPMailer(
        host="smtp.example.test",
        port=2525,
        username="user",
        password="secret",
        sender="no-reply@example.test",
        starttls=True,
        timeout_s=7,
    )
    mailer.send("to@example.test", "Subject", "<p>Hello</p>")
    assert len(_FakeSMTP.instances) == 1
    client = _FakeSMTP.instances[0]
    assert (client.host, client.port, client.timeout) == ("smtp.example.test", 2525, 7)
    assert client.tls is True
    assert client.ehlo_count == 2
    assert client.login_args == ("user", "secret")
    message = client.message
    assert message is not None
    assert message["To"] == "to@example.test"
    assert message["From"] == "no-reply@example.test"
    assert message["Subject"] == "Subject"
    assert "<p>Hello</p>" in message.get_content()


def test_smtp_mailer_logs_failure_and_raises(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    class _BrokenSMTP:
        def __init__(self, *args: object, **kwargs: object) -> None:
            raise OSError("smtp down")

    monkeypatch.setattr(smtplib, "SMTP", _BrokenSMTP)
    mailer = SMTPMailer(
        host="smtp.example.test",
        port=587,
        username="",
        password="",
        sender="no-reply@example.test",
        starttls=False,
    )
    with caplog.at_level(logging.ERROR):
        with pytest.raises(MailDeliveryError):
            mailer.send("to@example.test", "Subject", "<p>secret-token</p>")
    records = [record.getMessage() for record in caplog.records]
    assert any("email delivery failed" in item for item in records)
    assert all("secret-token" not in item for item in records)
