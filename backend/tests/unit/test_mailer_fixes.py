# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for auth/email fixes."""

import logging

import pytest

from app.core.mail import ConsoleMailer


def test_console_mailer_does_not_log_body_or_token_url(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="app.core.mail")
    token = "secret-reset-token-abc123"
    html = (
        "<p>Open "
        f'<a href="https://drama.example.test/reset-password?token={token}">link</a>'
        " to reset your password.</p>"
    )
    ConsoleMailer().send("user@example.test", "Reset your password", html)

    records = [r for r in caplog.records if r.name == "app.core.mail"]
    assert len(records) == 1
    message = records[0].getMessage()
    assert "user@example.test" in message
    assert "Reset your password" in message
    assert token not in message
    assert "reset-password" not in message
    assert "<p>" not in message
