from __future__ import annotations

import base64
import html
import json
import smtplib
import ssl
from email.message import EmailMessage
from io import BytesIO
from urllib.parse import quote

import qrcode


def onboarding_url(
    base_url: str,
    *,
    household: str,
    invite_url: str,
    dashboard_url: str,
    email: str,
    expires_at: str,
) -> str:
    payload = json.dumps(
        {
            "v": 1,
            "h": household,
            "i": invite_url,
            "d": dashboard_url,
            "e": email,
            "x": expires_at,
        },
        separators=(",", ":"),
    ).encode()
    encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    return f"{base_url.rstrip('/')}/#{encoded}"


def invitation_email_draft(
    email: str,
    household: str,
    join_url: str,
) -> dict[str, str]:
    return {
        "to": email,
        "subject": f"☀ You’re invited to {household} on HelioSlate",
        "body": (
            "☀  HELIOSLATE\n"
            "PRIVATE SOLAR INVITATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"You’ve been invited to view {household}, a private HelioSlate "
            "solar dashboard.\n\n"
            "See the household’s:\n"
            "  • Live solar generation, energy use, and grid exchange\n"
            "  • Production history and panel performance\n"
            "  • Read-only dashboard—only the owner can change access\n\n"
            "OPEN YOUR SECURE INVITATION\n"
            f"{join_url}\n\n"
            "Setup takes just a few minutes:\n"
            "  1. Install or open Tailscale on this device.\n"
            "  2. Accept the private connection.\n"
            "  3. Open HelioSlate and request access.\n"
            "  4. Wait while the household owner approves your access.\n\n"
            "The invitation alone never reveals solar data. HelioSlate remains "
            "private on the household’s own computer.\n\n"
            "Powered by sunshine. Protected by design.\n"
            "— HelioSlate"
        ),
    }


def mailto_url(email: str, household: str, join_url: str) -> str:
    draft = invitation_email_draft(email, household, join_url)
    return (
        f"mailto:{quote(draft['to'])}"
        f"?subject={quote(draft['subject'])}&body={quote(draft['body'])}"
    )


def send_invitation_email(
    *,
    smtp_host: str,
    smtp_port: int,
    sender: str,
    password: str,
    use_tls: bool,
    recipient: str,
    display_name: str | None,
    household: str,
    join_url: str,
) -> None:
    greeting = f"Hi {display_name}," if display_name else "Hello,"
    safe_greeting = html.escape(greeting)
    safe_household = html.escape(household)
    safe_join_url = html.escape(join_url, quote=True)
    message = EmailMessage()
    message["Subject"] = f"☀ You’re invited to {household} on HelioSlate"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        f"{greeting}\n\nYou’ve been invited to view {household}, a private "
        "HelioSlate solar dashboard.\n\n"
        "See live generation, household use, grid exchange, production history, "
        "and panel performance.\n\n"
        f"Open your secure invitation: {join_url}\n\n"
        "Install or open Tailscale, accept the private connection, then open "
        "HelioSlate and request access. The household owner must approve your "
        "read-only access before solar data appears.\n\n"
        "Powered by sunshine. Protected by design.\n— HelioSlate"
    )
    message.add_alternative(
        "<html><body style='margin:0;background:#091015;color:#f4f7fa;"
        "font-family:Arial,sans-serif;padding:32px 16px'>"
        "<div style='max-width:620px;margin:auto;background:#161d23;border:"
        "1px solid #2c353d;border-radius:24px;overflow:hidden'>"
        "<div style='height:8px;background:linear-gradient(90deg,#f4c95d,#58d5ad)'>"
        "</div><div style='padding:34px'>"
        "<p style='margin:0;color:#f4c95d;font-weight:bold;letter-spacing:2px'>"
        "☀ HELIOSLATE · PRIVATE SOLAR INVITATION</p>"
        f"<p style='margin:28px 0 12px'>{safe_greeting}</p>"
        f"<h1 style='font-size:32px;line-height:1.15;margin:0 0 14px'>"
        f"You’re invited to {safe_household}</h1>"
        "<p style='color:#b8c2cc;line-height:1.6'>Explore live generation, "
        "household use, grid exchange, production history, and panel performance "
        "through a private, read-only dashboard.</p>"
        f"<p style='margin:30px 0'><a style='display:inline-block;background:#f4c95d;"
        f"color:#11171d;padding:14px 20px;border-radius:12px;text-decoration:none;"
        f"font-weight:bold' href='{safe_join_url}'>Open secure invitation →</a></p>"
        "<p style='color:#9ca9b5;line-height:1.6'>Install or open Tailscale, accept "
        "the private connection, then request access. The household owner must "
        "approve you before any solar data appears.</p>"
        "<p style='margin:28px 0 0;color:#58d5ad'>Powered by sunshine. Protected "
        "by design.</p></div></div></body></html>",
        subtype="html",
    )
    code = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    code.add_data(join_url)
    code.make(fit=True)
    qr = code.make_image(fill_color="#11171d", back_color="#ffffff")
    output = BytesIO()
    qr.save(output)
    message.add_attachment(
        output.getvalue(),
        maintype="image",
        subtype="png",
        filename="helioslate-invitation.png",
    )
    _deliver_message(message, smtp_host, smtp_port, sender, password, use_tls)


def dashboard_update_draft(recipient: str, url: str) -> dict[str, str]:
    return {
        "to": recipient,
        "subject": "Open the latest HelioSlate dashboard",
        "body": (
            "Your household access is still approved. With Tailscale connected, "
            "open this link in your browser (Safari on iPhone):\n\n"
            f"{url}\n\n"
            "If your old shortcut still opens an older version, use Install app "
            "on the new page. On iPhone, choose Share > Add to Home Screen. "
            "Check that the new icon works before removing the old one."
        ),
    }


def send_dashboard_update(
    *, smtp_host: str, smtp_port: int, sender: str, password: str, draft: dict[str, str]
) -> None:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = draft["to"]
    message["Subject"] = draft["subject"]
    message.set_content(draft["body"])
    _deliver_message(message, smtp_host, smtp_port, sender, password, True)


def _deliver_message(
    message: EmailMessage,
    smtp_host: str,
    smtp_port: int,
    sender: str,
    password: str,
    use_tls: bool,
) -> None:
    context = ssl.create_default_context()
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, context=context, timeout=20) as client:
            client.login(sender, password)
            client.send_message(message)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as client:
            client.ehlo()
            if use_tls:
                client.starttls(context=context)
                client.ehlo()
            client.login(sender, password)
            client.send_message(message)
