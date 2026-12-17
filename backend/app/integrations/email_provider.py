import base64
import hashlib
import html
import logging
import os
import smtplib
from pathlib import Path
from email.message import EmailMessage
from email.utils import make_msgid
from uuid import uuid4
import boto3
from cryptography.fernet import Fernet
from app.core.config import settings as cfg

logger = logging.getLogger(__name__)
SENT_EMAILS_DIR = Path(__file__).resolve().parents[2] / "sent_emails"


def envelope():
    key = hashlib.sha256(
        b"interview-mail:" + cfg.jwt_secret_key.get_secret_value().encode()
    ).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def delivery_provider():
    if cfg.email_provider != "auto":
        return cfg.email_provider
    if (
        cfg.smtp_user
        or cfg.smtp_password.get_secret_value()
        or cfg.smtp_host != "127.0.0.1"
        or cfg.smtp_port != 1025
        or cfg.smtp_tls
    ):
        return "smtp"
    return "console"


def send(recipient, subject, body, html_body=None):
    provider = delivery_provider()
    if html_body is None:
        html_body = f"<html><body><pre>{html.escape(body)}</pre></body></html>"
    if provider == "ses":
        result = boto3.client("ses", region_name=cfg.ses_region).send_email(
            Source=cfg.from_email,
            Destination={"ToAddresses": [recipient]},
            Message={
                "Subject": {"Data": subject},
                "Body": {
                    "Text": {"Data": body},
                    "Html": {"Data": html_body},
                },
            },
        )
        return result["MessageId"]
    message = EmailMessage()
    message["From"] = cfg.from_email
    message["To"] = recipient
    message["Subject"] = subject
    message["Message-ID"] = make_msgid()
    message.set_content(body)
    message.add_alternative(html_body, subtype="html")
    if provider == "console":
        SENT_EMAILS_DIR.mkdir(parents=True, exist_ok=True)
        file_id = uuid4().hex
        text_path = SENT_EMAILS_DIR / f"{file_id}.txt"
        html_path = SENT_EMAILS_DIR / f"{file_id}.html"
        for path, content in (
            (text_path, message.get_body(("plain",)).get_content()),
            (html_path, html_body),
        ):
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as email_file:
                email_file.write(content)
        logger.info(
            "Local email to %s\nText email:\n%s\nHTML email:\n%s\nSaved to %s and %s",
            recipient,
            body,
            html_body,
            text_path,
            html_path,
        )
    elif provider == "smtp":
        import ssl

        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as smtp:
            if cfg.smtp_tls:
                smtp.starttls(context=ssl.create_default_context())
            if cfg.smtp_user:
                smtp.login(cfg.smtp_user, cfg.smtp_password.get_secret_value())
            smtp.send_message(message)
    else:
        raise ValueError(f"Unknown email provider: {provider}")
    return str(message["Message-ID"])
