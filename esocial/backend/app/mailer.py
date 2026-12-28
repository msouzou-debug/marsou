"""E-mail. Every message is written to email_outbox; it is also sent when SMTP is configured."""
import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from .config import settings
from .db import now
from .models import EmailOutbox

log = logging.getLogger("esocial.mail")


def draft_bytes(msg: EmailMessage) -> bytes:
    """The message as a file for Outlook. A long Greek subject is cut into encoded pieces; Outlook drops a space that stands
    at the edge of a piece and joins two words («αναφορικάμε»). Here the pieces are cut inside words, never at a space."""
    import base64
    import re

    raw, subject = msg.as_bytes(), str(msg["Subject"] or "")
    if subject.isascii():
        return raw
    parts, cur = [], ""
    for ch in subject:
        if len((cur + ch).encode()) > 36 and ch != " " and not cur.endswith(" "):
            parts.append(cur)
            cur = ""
        cur += ch
    parts.append(cur)
    line = b"Subject: " + b"\n ".join(b"=?utf-8?b?" + base64.b64encode(p.encode()) + b"?=" for p in parts)
    return re.sub(rb"(?m)^Subject:.*(?:\r?\n[ \t].*)*", lambda _: line, raw, count=1)


FOOTER = "\n\n--\nΑυτόματο μήνυμα από το eSocial · Οργανισμός Κρατικών Υπηρεσιών Υγείας (ΟΚΥπΥ)\nAutomatic message from eSocial · State Health Services Organisation (SHSO)"


def send(db: Session, to: str, subject: str, body: str, attachments: list[tuple[str, bytes, str]] | None = None) -> None:
    """attachments = [(file name, content, mime type)]. The outbox keeps their names, not the files."""
    body += FOOTER
    note = "".join(f"\n[συνημμένο / attachment: {n}]" for n, _, _ in attachments or [])
    row = EmailOutbox(to=to, subject=subject, body=body + note)
    db.add(row)
    if settings.mail_mode == "graph":
        try:
            from . import graph

            graph.send_mail(to, subject, body, attachments)
            row.sent_at = now()
        except Exception as e:
            log.warning("graph mail to %s failed: %s", to, e)
            row.error = str(e)[:500]
        return
    if settings.mail_mode != "smtp" or not settings.smtp_host:
        return
    try:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = settings.mail_from, to, subject
        msg.set_content(body)
        for name, data, mime in attachments or []:
            main, _, sub = mime.partition("/")
            msg.add_attachment(data, maintype=main, subtype=sub.split(";")[0] or "octet-stream", filename=name)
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


def teams(text: str) -> None:
    """Posts a short notice to the Marketing channel in Teams, when TEAMS_WEBHOOK_URL is set.
    NOT TESTED against a real webhook; newer Teams workflows may expect an Adaptive Card body."""
    if not settings.teams_webhook:
        return
    try:
        import httpx

        httpx.post(settings.teams_webhook, json={"text": text}, timeout=10)
    except Exception as e:  # a notice must never stop the workflow
        log.warning("teams notice failed: %s", e)
