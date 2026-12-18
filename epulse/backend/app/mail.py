"""Outgoing e-mail over SMTP. A stop-gap until IT sets up Microsoft Graph: everything that sends goes through send(),
so only this file changes then. Settings are typed on the Data sources screen; the password is kept encrypted.
The SMTP server is expected inside the network, so no proxy is used."""
import smtplib
import ssl
from email.message import EmailMessage
from typing import Iterable

from . import vault

SECURITY = ("starttls", "ssl", "none")


def configured(db) -> bool:
    return bool(vault.get(db, "mail_host") and vault.get(db, "mail_from"))


def send(db, to: Iterable[str], subject: str, text: str, attachments: Iterable[tuple[str, bytes, str]] = ()) -> int:
    """Sends one message per recipient, so nobody sees the others' addresses. Returns how many were sent.
    attachments: (file name, bytes, mime type such as application/pdf)."""
    host, sender = vault.get(db, "mail_host"), vault.get(db, "mail_from")
    if not host or not sender:
        raise RuntimeError("E-mail is not set up. Save the mail server and the sender address first")
    sec = (vault.get(db, "mail_security") or "starttls").lower()
    port = int(vault.get(db, "mail_port") or {"ssl": 465, "none": 25}.get(sec, 587))
    user, pw = vault.get(db, "mail_user"), vault.get(db, "mail_password")
    to = [t for t in dict.fromkeys(x.strip().lower() for x in to) if "@" in t and not t.endswith(".invalid")]
    if not to:
        raise RuntimeError("No recipient has a usable e-mail address")
    ctx = ssl.create_default_context()
    smtp = smtplib.SMTP_SSL(host, port, timeout=30, context=ctx) if sec == "ssl" else smtplib.SMTP(host, port, timeout=30)
    with smtp:
        if sec == "starttls":
            smtp.starttls(context=ctx)
        if user:
            smtp.login(user, pw)
        for addr in to:
            m = EmailMessage()
            m["From"], m["To"], m["Subject"] = sender, addr, subject
            m["Auto-Submitted"] = "auto-generated"
            m.set_content(text)
            for name, data, mime in attachments:
                main, _, sub = mime.partition("/")
                m.add_attachment(data, maintype=main, subtype=sub or "octet-stream", filename=name)
            smtp.send_message(m)
    return len(to)


FOOT = {"el": "\n\nΑυτόματο μήνυμα από το ePulse · Οργανισμός Κρατικών Υπηρεσιών Υγείας (ΟΚΥπΥ)",
        "en": "\n\nAutomatic message from ePulse · State Health Services Organisation (SHSO)"}
