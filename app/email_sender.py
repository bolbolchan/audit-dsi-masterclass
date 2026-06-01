from __future__ import annotations

import asyncio
import logging
import os
import smtplib
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# SMTP configuration – read once at import time from environment variables
# ---------------------------------------------------------------------------
SMTP_HOST: str = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER: str = os.getenv("SMTP_USER", "")
SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM: str = os.getenv("SMTP_FROM", "audit@example.com")


def _build_message(to_email: str, name: str, pdf_bytes: bytes) -> MIMEMultipart:
    """Build the MIME message with an HTML body and the PDF attachment."""

    msg = MIMEMultipart()
    msg["From"] = SMTP_FROM
    msg["To"] = to_email
    msg["Subject"] = "Votre Audit de Maturité IT — Masterclass DSI"

    html_body = (
        f"<p>Bonjour {name},</p>"
        "<p>Veuillez trouver ci-joint votre audit personnalisé de maturité IT.</p>"
        "<p>Cordialement,<br>L'équipe Masterclass DSI</p>"
    )
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    pdf_part = MIMEApplication(pdf_bytes, _subtype="pdf")
    pdf_part.add_header(
        "Content-Disposition",
        "attachment",
        filename="audit_maturite_it.pdf",
    )
    msg.attach(pdf_part)

    return msg


def _send_smtp(msg: MIMEMultipart, to_email: str) -> None:
    """Blocking helper that opens an SMTP connection and sends *msg*."""

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.starttls()
        if SMTP_USER:
            server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_FROM, to_email, msg.as_string())


async def send_audit_email(to_email: str, name: str, pdf_bytes: bytes) -> bool:
    """Send the audit PDF to *to_email* asynchronously.

    Returns ``True`` on success, ``False`` on failure (the exception is logged).
    """

    msg = _build_message(to_email, name, pdf_bytes)

    try:
        await asyncio.to_thread(_send_smtp, msg, to_email)
        logger.info("Audit email sent successfully to %s", to_email)
        return True
    except Exception:
        logger.exception("Failed to send audit email to %s", to_email)
        return False
