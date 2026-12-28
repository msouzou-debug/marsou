"""Connection settings the administrator can change from the Settings screen, without touching the server.

A value saved on the screen is kept in the app_settings table and wins over the server's settings file. A key, secret
or token is stored encrypted (the key comes from SECRET_KEY, which lives only in the settings file) and is never sent
back to the browser: the screen only says whether one is set. "Reset" removes the saved value, and the settings file
counts again. Each process re-reads the table every REFRESH seconds, so a change reaches the second web process and
the background worker within half a minute.
"""
import base64
import hashlib
import re
import time

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import now
from .models import AppSetting

REFRESH = 30
# key: (attribute on settings, type, group, lowest, highest). Types: str | bool | int | secret | choice:a,b
FIELDS: dict[str, tuple] = {
    "mail_mode": ("mail_mode", "choice:graph,outbox", "mail"),
    "graph_tenant": ("graph_tenant", "str", "mail"),
    "graph_client": ("graph_client", "str", "mail"),
    "graph_secret": ("graph_secret", "secret", "mail"),
    "graph_send_from": ("graph_send_from", "str", "mail"),
    "gateway_key": ("gateway_key", "secret", "assistant"),
    "gateway_model": ("gateway_model", "str", "assistant"),
    "ai_proxy": ("ai_proxy", "str", "assistant"),
    "meta_token": ("meta_token", "secret", "networks"),
    "meta_api_version": ("meta_api_version", "str", "networks"),
    "net_proxy": ("net_proxy", "str", "networks"),
    "meta_ads": ("meta_ads", "bool", "networks"),
    "meta_ad_account": ("meta_ad_account", "str", "networks"),
    "meta_collect": ("meta_collect", "bool", "inbox"),
    "patient_rights_email": ("patient_rights_email", "str", "inbox"),
    "tone_auto": ("tone_auto", "bool", "inbox"),
    "inbox_keep_months": ("inbox_keep_months", "int", "inbox", 1, 120),
    "listen_keywords": ("listen_keywords", "str", "inbox"),
    "listen_feeds": ("listen_feeds", "str", "inbox"),
    "listen_topics": ("listen_topics", "str", "inbox"),
    "listen_cyprus_only": ("listen_cyprus_only", "bool", "inbox"),
    "listen_outlets": ("listen_outlets", "str", "inbox"),
    "spokesperson_name": ("spokesperson_name", "str", "inbox"),
    "spokesperson_email": ("spokesperson_email", "str", "inbox"),
    "brief_daily": ("brief_daily", "bool", "inbox"),
    "brief_hour": ("brief_hour", "int", "inbox", 0, 23),
    "board_note": ("board_note", "bool", "inbox"),
    "board_note_hour": ("board_note_hour", "int", "inbox", 0, 23),
    "alert_negative": ("alert_negative", "bool", "inbox"),
    "weekly_summary": ("weekly_summary", "bool", "inbox"),
    "weekly_summary_to": ("weekly_summary_to", "str", "inbox"),
    "keydate_remind": ("keydate_remind", "bool", "calendar"),
    "keydate_days": ("keydate_days", "str", "calendar"),
    "earchive_url": ("earchive_url", "str", "archive"),
    "earchive_token": ("earchive_token", "secret", "archive"),
    "earchive_category": ("earchive_category", "str", "archive"),
    "earchive_site": ("earchive_site", "str", "archive"),
    "earchive_sender": ("earchive_sender", "str", "archive"),
    "password_min": ("password_min", "int", "signin", 6, 64),
    "login_max_fails": ("login_max_fails", "int", "signin", 3, 20),
    "login_lock_minutes": ("login_lock_minutes", "int", "signin", 1, 1440),
    "ad_enabled": ("ad_enabled", "bool", "signin"),
    "ad_server": ("ad_server", "str", "signin"),
    "ad_port": ("ad_port", "int", "signin", 1, 65535),
    "ad_use_ssl": ("ad_use_ssl", "bool", "signin"),
    "ad_ca_file": ("ad_ca_file", "str", "signin"),
    "ad_domain": ("ad_domain", "str", "signin"),
}
GROUPS = ["mail", "assistant", "networks", "inbox", "calendar", "archive", "signin"]
_BASE = {k: getattr(settings, f[0]) for k, f in FIELDS.items()}  # what the settings file (or the default) says
_BASE_GATEWAY_URL = settings.gateway_url
_applied: set[str] = set()
_unreadable: set[str] = set()
_last = 0.0


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("app-settings:" + settings.secret_key).encode()).digest()))


def _parse(key: str, raw: str):
    kind = FIELDS[key][1]
    if kind == "bool":
        return raw == "1"
    if kind == "int":
        return int(raw)
    if kind == "secret":
        return _fernet().decrypt(raw.encode()).decode()
    return raw


def check(key: str, value) -> str:
    """Returns the text to store, or raises ValueError with a message for the administrator."""
    f = FIELDS[key]
    kind = f[1]
    if kind == "bool":
        return "1" if value in (True, 1, "1", "true") else "0"
    if kind == "int":
        n = int(value)
        if not f[3] <= n <= f[4]:
            raise ValueError(f"{key}: {f[3]} to {f[4]}")
        return str(n)
    text = str(value).strip()
    limit = 6000 if key in ("listen_keywords", "listen_topics", "listen_outlets") else 2000
    if len(text) > limit or any(c in text for c in "\r\n\x00"):
        raise ValueError(f"{key}: one line, up to {limit} characters")
    if kind.startswith("choice:") and text not in kind[7:].split(","):
        raise ValueError(f"{key}: one of {kind[7:]}")
    if key == "meta_api_version" and text and not re.fullmatch(r"v\d{1,3}\.\d", text):
        raise ValueError("meta_api_version: like v25.0, or empty")
    if key == "meta_ad_account" and text and not re.fullmatch(r"(act_)?\d{5,20}", text):
        raise ValueError("meta_ad_account: the ad account's number, digits only")
    if key in ("patient_rights_email", "spokesperson_email") and text and not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", text):
        raise ValueError("patient_rights_email: one e-mail address, or empty")
    if key == "weekly_summary_to" and any(not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", a.strip()) for a in text.split(",") if a.strip()):
        raise ValueError("weekly_summary_to: e-mail addresses separated by commas")
    if key == "keydate_days" and not re.fullmatch(r"\s*\d{1,2}(\s*,\s*\d{1,2}){0,3}\s*", text):
        raise ValueError("keydate_days: up to four numbers of days separated by commas, for example 7,2")
    if key == "listen_feeds" and any(not u.startswith("https://") for u in text.split()):
        raise ValueError("listen_feeds: addresses that start with https://, separated by a space")
    if key in ("earchive_url", "ai_proxy", "net_proxy") and text and not text.startswith(("http://", "https://")):
        raise ValueError(f"{key}: an address that starts with http:// or https://")
    return _fernet().encrypt(text.encode()).decode() if kind == "secret" else text


def refresh(db: Session, force: bool = False) -> None:
    """Puts the saved values on the settings object. A key with no saved value is left alone, unless it had one
    before: then the settings file's value comes back."""
    global _last
    if not force and time.monotonic() - _last < REFRESH:
        return
    _last = time.monotonic()
    rows = {r.key: r.value for r in db.scalars(select(AppSetting)) if r.key in FIELDS}
    before = (settings.graph_tenant, settings.graph_client, settings.graph_secret)
    for key in _applied - rows.keys():
        setattr(settings, FIELDS[key][0], _BASE[key])
    _unreadable.clear()
    for key, raw in rows.items():
        try:
            setattr(settings, FIELDS[key][0], _parse(key, raw))
        except (InvalidToken, ValueError):  # SECRET_KEY changed since the secret was saved: it must be typed again
            _unreadable.add(key)
            setattr(settings, FIELDS[key][0], _BASE[key])
    if _applied or rows:
        settings.gateway_url = _BASE_GATEWAY_URL or ("https://api.anthropic.com" if settings.gateway_key else "")
    _applied.clear()
    _applied.update(rows)
    if before != (settings.graph_tenant, settings.graph_client, settings.graph_secret):
        from . import graph

        graph._app_token.clear()  # the old sign-in to Microsoft no longer matches


def describe(db: Session) -> list[dict]:
    refresh(db, force=True)
    rows = {r.key: r for r in db.scalars(select(AppSetting))}
    out = []
    for key, f in FIELDS.items():
        kind, row, cur = f[1], rows.get(key), getattr(settings, f[0])
        item = {"key": key, "group": f[2], "type": kind.split(":")[0], "source": "screen" if row else ("file" if _BASE[key] not in ("", None) else "none"),
                "updated_by": row.updated_by if row else None, "updated_at": row.updated_at.isoformat() if row else None}
        if kind == "secret":
            item.update(set=bool(cur), unreadable=key in _unreadable)  # the value itself never leaves the server
        else:
            item["value"] = cur
        if kind.startswith("choice:"):
            item["choices"] = kind[7:].split(",")
        if kind == "int":
            item.update(min=f[3], max=f[4])
        out.append(item)
    return out


def save(db: Session, values: dict, reset: list[str], who: str) -> dict:
    """Returns {key: [before, after]} for the audit log. Secrets appear only as "set" / "removed"."""
    changed: dict = {}
    rows = {r.key: r for r in db.scalars(select(AppSetting))}
    for key in reset:
        if key in FIELDS and key in rows:
            db.delete(rows.pop(key))
            changed[key] = ["saved on the screen", "back to the settings file"]
    for key, value in values.items():
        if key not in FIELDS or key in reset:
            continue
        kind = FIELDS[key][1]
        if kind == "secret" and not str(value or "").strip():
            continue  # an empty box means "keep what is there"
        stored = check(key, value)
        cur = getattr(settings, FIELDS[key][0])
        if kind != "secret" and key not in rows and _parse(key, stored) == cur:
            continue  # same as the settings file: nothing to save
        if kind != "secret" and key in rows and rows[key].value == stored:
            continue
        changed[key] = ["(hidden)", "set"] if kind == "secret" else [cur, _parse(key, stored)]
        if key in rows:
            rows[key].value, rows[key].updated_by, rows[key].updated_at = stored, who, now()
        else:
            db.add(AppSetting(key=key, value=stored, updated_by=who, updated_at=now()))
    db.flush()
    refresh(db, force=True)
    return changed
