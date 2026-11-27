from __future__ import annotations

import asyncio
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from app.core.config import get_settings


class EmailDeliveryError(RuntimeError):
    pass


def email_delivery_configured() -> bool:
    settings = get_settings()
    return bool(settings.smtp_host and settings.smtp_from_email)


async def send_password_reset_email(email: str, display_name: str, code: str) -> None:
    settings = get_settings()
    if not email_delivery_configured():
        raise EmailDeliveryError("El envio de correo no esta configurado en el servidor.")

    safe_name = display_name.replace("\r", " ").replace("\n", " ").strip()
    message = EmailMessage()
    message["Subject"] = "Codigo para restablecer tu contrasena de App Medica"
    message["From"] = formataddr((settings.smtp_from_name, settings.smtp_from_email))
    message["To"] = email
    message.set_content(
        f"Hola {safe_name},\n\n"
        f"Tu codigo de restablecimiento es: {code}\n\n"
        "Caduca en 15 minutos y solo puede utilizarse una vez. "
        "Si no solicitaste este cambio, ignora este mensaje.\n\n"
        "App Medica"
    )

    await asyncio.to_thread(_send_message, message)


def _send_message(message: EmailMessage) -> None:
    settings = get_settings()
    context = ssl.create_default_context()
    try:
        if settings.smtp_use_ssl:
            server = smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                timeout=settings.smtp_timeout_seconds,
                context=context,
            )
        else:
            server = smtplib.SMTP(
                settings.smtp_host,
                settings.smtp_port,
                timeout=settings.smtp_timeout_seconds,
            )
        with server:
            if settings.smtp_starttls and not settings.smtp_use_ssl:
                server.starttls(context=context)
            if settings.smtp_username and settings.smtp_password:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError("No se pudo enviar el correo de recuperacion.") from exc
