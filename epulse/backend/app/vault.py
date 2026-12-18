"""Connection settings typed on the Data sources screen. Secrets are encrypted with a key derived from SECRET_KEY,
never returned to the browser and never written to the audit log. Changing SECRET_KEY makes them unreadable."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from .config import settings
from .models import Setting

# key: (secret?, what it is)
KEYS = {
    "ga4_property": (False, "GA4 property ID (digits)"),
    "google_sa_json": (True, "Google service-account key (JSON). Used for GA4, Search Console and Google Ads"),
    "gsc_site": (False, "Search Console property, e.g. sc-domain:shso.org.cy"),
    "gads_customer": (False, "Google Ads customer ID (digits, no dashes)"),
    "gads_login_customer": (False, "Google Ads manager account ID, if the account sits under one"),
    "gads_developer_token": (True, "Google Ads API developer token (optional, only for accounts that still use one)"),
    "meta_account": (False, "Meta ad account ID (act_...)"),
    "meta_token": (True, "Meta system-user token with ads_read"),
    "psi_key": (True, "PageSpeed Insights API key"),
    "cms_url": (False, "WordPress REST address, e.g. https://www.shso.org.cy/wp-json/wp/v2"),
    "mail_host": (False, "Mail server (SMTP) address"),
    "mail_port": (False, "Mail server port (587, 465 or 25)"),
    "mail_security": (False, "Mail encryption: starttls, ssl or none"),
    "mail_user": (False, "Mail account, if the server asks for sign-in"),
    "mail_password": (True, "Mail account password"),
    "mail_from": (False, "Sender address, e.g. epulse@shso.org.cy"),
    "ai_key": (True, "Anthropic API key for the assistant"),
    "ai_model": (False, "Assistant model"),
}


def _f() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("epulse-vault:" + settings.secret_key).encode()).digest()))


def get(db: Session, key: str) -> str:
    row = db.get(Setting, key)
    if not row or not row.value:
        return ""
    if not row.secret:
        return row.value
    try:
        return _f().decrypt(row.value.encode()).decode()
    except InvalidToken:
        return ""  # SECRET_KEY changed: the screen asks for the value again


def put(db: Session, key: str, value: str, by: str) -> None:
    secret = KEYS[key][0]
    row = db.get(Setting, key) or Setting(key=key, secret=secret)
    row.value = _f().encrypt(value.encode()).decode() if secret and value else value
    row.secret, row.updated_by = secret, by
    db.add(row)


def state(db: Session) -> dict:
    """For the screen: plain values as they are, secrets only as set / not set."""
    out = {}
    for k, (secret, what) in KEYS.items():
        v = get(db, k)
        out[k] = {"secret": secret, "what": what, "set": bool(v), "value": "" if secret else v}
    return out
