"""Settings > Email: the Microsoft Graph values, a test message and the switch that turns sending on.

The client secret is written to its own 0600 file (ehire/mail/graph_config.py) and never to the database, the audit
log, a log line, a flash message or a page. The form always comes back with the secret field empty.
"""
import re
from datetime import datetime, timezone

from flask import current_app, flash, redirect, render_template, request, url_for

from ..auth import current_user, permission_required
from ..extensions import db
from ..mail import graph_config as gc
from ..mail.backends import GraphBackend, MailError, backend_name
from ..mail.layout import render_test_email
from ..mail.outbox import pending_counts
from ..models import MAX_ATTEMPTS, MailOutbox, audit, get_setting
from ..services.request_dates import format_date, parse_date
from ..services.request_flash import flash_key
from . import bp

TEST_EVENT = "mail_test"  # `mail_outbox.event` of the test message, so the email log shows it


def _stored_form():
    values = {f: (get_setting(gc.SETTING[f], "") or "").strip() for f in gc.FIELDS}
    day, _left = gc.expiry()
    values["expires"] = format_date(day) if day else ""
    return values


def _status():
    resolved = gc.resolve()
    day, left = gc.expiry()
    at = None
    try:
        at = datetime.fromisoformat(get_setting(gc.TEST_AT, "") or "")
    except ValueError:
        pass
    set_at = None
    try:
        set_at = datetime.fromisoformat(get_setting(gc.SECRET_SET_AT, "") or "")
    except ValueError:
        pass
    waiting, old = pending_counts()
    return {
        "backend": backend_name(),
        "sources": {name: resolved[name][1] for name in (*gc.FIELDS, "secret")},
        "file_state": resolved["file_state"],
        "secret_path": gc.secret_path(),
        "complete": all(resolved[k][0] for k in (*gc.FIELDS, "secret")),
        "secret_set_at": set_at,
        "expires": day,
        "days_left": left,
        "expiry_warn": left is not None and left <= gc.WARN_DAYS,
        "test_state": gc.test_state(),
        "test_at": at,
        "test_error": get_setting(gc.TEST_ERROR, "") or "",
        "waiting": waiting,
        "too_old": old,
    }


def _page(values=None, errors=None, confirm=None, code=200):
    return render_template("settings/email.html", status=_status(), values=values or _stored_form(), errors=errors or {},
                           confirm=confirm), code


@bp.get("/email", endpoint="email")
@permission_required("settings.manage")
def email_page():
    return _page()


@bp.post("/email/save")
@permission_required("settings.manage")
def email_save():
    me = current_user().id
    before = _stored_form()
    typed = {f: (request.form.get(f) or "").strip() for f in gc.FIELDS}
    secret = (request.form.get("client_secret") or "").strip()
    remove = request.form.get("remove_secret") == "1"
    expires_text = (request.form.get("expires") or "").strip()
    errors = {f: gc.validate(f, typed[f]) for f in gc.FIELDS if gc.validate(f, typed[f])}
    if secret and remove:
        errors["client_secret"] = "settings.email.error.secret_and_remove"
    elif secret and gc.validate_secret(secret):
        errors["client_secret"] = gc.validate_secret(secret)
    expires = None
    if expires_text:
        try:
            expires = parse_date(expires_text)
        except ValueError:
            errors["expires"] = "settings.email.error.expires"
    if errors:
        return _page(values=dict(typed, expires=expires_text), errors=errors, code=400)

    changed = [f for f in gc.FIELDS if typed[f] != before[f]]
    secret_action = None
    try:
        if secret:
            gc.write_secret(secret)
            secret_action = "set"
        elif remove and gc.remove_secret():
            secret_action = "removed"
    except gc.SecretFileError:
        db.session.rollback()
        flash("settings.email.error.secret_file", "danger")
        return _page(values=dict(typed, expires=expires_text), code=500)
    for f in changed:
        gc.put(gc.SETTING[f], typed[f], me)
    if changed:
        audit("mail_settings_saved", user_id=me, object_type="setting", object_id="mail_graph",
              detail={"fields": changed, "before": {f: before[f] for f in changed}, "after": {f: typed[f] for f in changed}})
    if secret_action == "set":
        gc.put(gc.SECRET_SET_AT, datetime.now(timezone.utc).isoformat(), me)
        audit("mail_secret_set", user_id=me, object_type="setting", object_id="mail_graph", detail={"credential": "set"})
    elif secret_action == "removed":
        gc.put(gc.SECRET_SET_AT, "", me)
        audit("mail_secret_removed", user_id=me, object_type="setting", object_id="mail_graph",
              detail={"credential": "removed"})
    new_expires = expires.isoformat() if expires else ""
    if new_expires != (get_setting(gc.SECRET_EXPIRES, "") or ""):
        gc.put(gc.SECRET_EXPIRES, new_expires, me)
        audit("mail_settings_saved", user_id=me, object_type="setting", object_id="mail_graph",
              detail={"fields": ["expires"], "before": {"expires": before["expires"]}, "after": {"expires": new_expires}})
    values_changed = bool(changed or secret_action)
    if values_changed:
        gc.mark_changed(me)
    db.session.commit()
    flash("settings.saved", "success")
    if values_changed and backend_name() == "graph":
        flash("settings.email.retest", "warning")
    return redirect(url_for("settings.email"))


def _scrub(text):
    """The error text for the page and the settings row: only what MailError says, with the secret masked."""
    secret = gc.resolve()["secret"][0]
    text = (text or "").replace(secret, "***") if secret else (text or "")
    return re.sub(r"\s+", " ", text).strip()[:300]


@bp.post("/email/test")
@permission_required("settings.manage")
def email_test():
    user = current_user()
    to = (user.email or "").strip()
    if not to:
        flash("settings.email.test.no_address", "danger")
        return redirect(url_for("settings.email"))
    if not gc.complete():
        flash("settings.email.test.incomplete", "danger")
        return redirect(url_for("settings.email"))
    sender = gc.resolve()["sender"][0]
    subject, html, text = render_test_email(user, user.language, current_app.config.get("EHIRE_BASE_URL", ""),
                                            current_app.jinja_env, sender)
    error = None
    try:
        GraphBackend.from_settings(opener=current_app.config.get("MAIL_GRAPH_OPENER"), timeout=15).send(to, subject, html, text)
    except MailError as exc:
        error = _scrub(str(exc)) or "Graph error"
    except Exception as exc:  # noqa: BLE001  never show anything but the class
        error = "Unexpected error: %s" % type(exc).__name__
    ok = error is None
    now = datetime.now(timezone.utc)
    db.session.add(MailOutbox(
        event=TEST_EVENT, to_user_id=user.id, to_email=to, language=(user.language or "el"), subject=subject, html=html,
        text=text, state="sent" if ok else "failed", attempts=1 if ok else MAX_ATTEMPTS, last_error=error,
        sent_at=now if ok else None))
    gc.record_test(ok, error, user.id)
    audit("mail_test_sent", user_id=user.id, object_type="setting", object_id="mail_graph",
          detail={"ok": ok, "error": error})
    db.session.commit()
    flash("settings.email.test.ok" if ok else "settings.email.test.failed", "success" if ok else "danger")
    return redirect(url_for("settings.email"))


@bp.post("/email/backend")
@permission_required("settings.manage")
def email_backend():
    me = current_user().id
    action = (request.form.get("action") or "").strip()
    before = backend_name()
    if action == "off":
        if before != "outbox_only":
            gc.put("mail_backend", "outbox_only", me)
            audit("mail_sending_off", user_id=me, object_type="setting", object_id="mail_backend",
                  detail={"before": before, "after": "outbox_only"})
            db.session.commit()
        flash("settings.email.switch.off_done", "success")
        return redirect(url_for("settings.email"))
    if action != "on":
        flash("validation.choose", "danger")
        return redirect(url_for("settings.email"))
    if not gc.complete() or gc.test_state() != "passed":
        flash("settings.email.switch.need_test", "danger")
        return redirect(url_for("settings.email"))
    if request.form.get("confirm") != "1":
        waiting, old = pending_counts()
        return _page(confirm={"send": waiting - old, "expired": old})
    waiting, old = pending_counts()
    if before != "graph":
        gc.put("mail_backend", "graph", me)
        audit("mail_sending_on", user_id=me, object_type="setting", object_id="mail_backend",
              detail={"before": before, "after": "graph", "waiting": waiting, "expired": old})
        db.session.commit()
    flash_key("settings.email.switch.on_done", "success", send=waiting - old, expired=old)
    return redirect(url_for("settings.email"))

