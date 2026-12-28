from email.message import EmailMessage

import aiosmtplib

from app.core.config import settings
from app.core.errors import DomainError


async def send_mail(recipient: str, subject: str, body: str) -> None:
    if not settings.smtp_host:
        raise DomainError("smtp_disabled", "Настройте SMTP для отправки писем", 503)
    message = EmailMessage()
    message["From"] = settings.smtp_sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    try:
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username or None,
            password=settings.smtp_password or None,
            start_tls=settings.smtp_starttls,
            timeout=10,
        )
    except (aiosmtplib.SMTPException, OSError) as exc:
        raise DomainError("mail_error", "Почтовый сервис недоступен", 503) from exc
