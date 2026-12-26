# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""HTML templates for auth emails. Every user-controlled value is HTML-escaped."""

from html import escape

from app.core.config import get_settings


def _link(path: str, token: str) -> str:
    return f"{get_settings().APP_BASE_URL.rstrip('/')}{path}?token={token}"


def _anchor(link: str) -> str:
    safe = escape(link, quote=True)
    return f'<a href="{safe}">{escape(link)}</a>'


def render_verify_email(display_name: str, token: str) -> tuple[str, str]:
    link = _link("/verify-email", token)
    html = (
        f"<p>Hi {escape(display_name)},</p>"
        f"<p>Open {_anchor(link)} to verify your email address.</p>"
        "<p>This link expires in 30 minutes.</p>"
    )
    return "Verify your email address", html


def render_reset_password(display_name: str, token: str) -> tuple[str, str]:
    link = _link("/reset-password", token)
    html = (
        f"<p>Hi {escape(display_name)},</p>"
        f"<p>Open {_anchor(link)} to reset your password.</p>"
        "<p>This link expires in 30 minutes. If you did not request a password reset, "
        "you can ignore this email.</p>"
    )
    return "Reset your password", html


def render_email_change_notice(display_name: str, new_email: str) -> tuple[str, str]:
    html = (
        f"<p>Hi {escape(display_name)},</p>"
        f"<p>A request was made to change your email address to {escape(new_email)}. "
        "We sent a confirmation link to the new address.</p>"
        "<p>If this was not you, change your password immediately.</p>"
    )
    return "Email change requested", html


def render_email_change_confirm(display_name: str, token: str) -> tuple[str, str]:
    link = _link("/email-change", token)
    html = (
        f"<p>Hi {escape(display_name)},</p>"
        f"<p>Open {_anchor(link)} to confirm your new email address.</p>"
        "<p>This link expires in 30 minutes.</p>"
    )
    return "Confirm your new email address", html
