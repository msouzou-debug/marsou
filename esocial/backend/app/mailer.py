"""E-mail. Every message is written to email_outbox; it is also sent when SMTP is configured."""
import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from .config import settings
from .db import now
from .models import EmailOutbox

log = logging.getLogger("esocial.mail")


def send(db: Session, to: str, subject: str, body: str) -> None:
    row = EmailOutbox(to=to, subject=subject, body=body)
    db.add(row)
    if not settings.smtp_host:
        return
    try:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = settings.mail_from, to, subject
        msg.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
            if settings.smtp_starttls:
                s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
        row.sent_at = now()
    except Exception as e:  # the workflow must not fail because the mail server is down
        log.warning("mail to %s failed: %s", to, e)
        row.error = str(e)[:500]
