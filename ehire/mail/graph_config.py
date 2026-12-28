"""Where the Microsoft Graph mail values live and how they are read.

Tenant id, client id and sender mailbox are settings rows. The client secret is NEVER in the database: it sits in one
small file of its own (mode 0600), written atomically. Precedence when a backend is built: a value saved on the
Settings page wins; when it is empty, the environment variable (EHIRE_GRAPH_*) is used.

Nothing here returns the secret to a page, a log or an audit row. `values()` is for the backend only.
"""
import hashlib
import os
import re
import stat
import tempfile
from datetime import date, datetime, timezone

from ..extensions import db
from ..models import Setting, get_setting

FIELDS = ("tenant", "client_id", "sender")
SETTING = {"tenant": "mail_graph_tenant", "client_id": "mail_graph_client_id", "sender": "mail_graph_sender"}
ENV = {"tenant": "EHIRE_GRAPH_TENANT", "client_id": "EHIRE_GRAPH_CLIENT_ID", "sender": "EHIRE_GRAPH_SENDER",
       "secret": "EHIRE_GRAPH_CLIENT_SECRET"}
SECRET_SET_AT = "mail_graph_secret_set_at"
SECRET_EXPIRES = "mail_graph_secret_expires"
TEST_OK, TEST_AT, TEST_ERROR, TEST_SIG = ("mail_graph_test_ok", "mail_graph_test_at", "mail_graph_test_error",
                                          "mail_graph_test_sig")
SECRET_FILE_NAME = "mail-graph-secret"
SECRET_MAX = 512
WARN_DAYS = 30

_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_DOMAIN = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$")
_EMAIL = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$")


class SecretFileError(Exception):
    """The secret file could not be written or removed. The text names no secret."""


# ------------------------------------------------------------------------------------------------ validation
def validate(field, value):
    """The error string key for a typed non-secret value, or None. An empty value is allowed (it clears the row)."""
    if not value:
        return None
    if field == "tenant":
        return None if _GUID.match(value) or _DOMAIN.match(value) else "settings.email.error.tenant"
    if field == "client_id":
        return None if _GUID.match(value) else "settings.email.error.client_id"
    if field == "sender":
        return None if len(value) <= 200 and _EMAIL.match(value) else "settings.email.error.sender"
    return "validation.choose"


def validate_secret(value):
    """The error string key for a typed secret, or None. The caller has already trimmed it."""
    if not 1 <= len(value) <= SECRET_MAX or any(ord(c) < 32 or ord(c) == 127 for c in value):
        return "settings.email.error.secret"
    return None


# ------------------------------------------------------------------------------------------------ the secret file
def secret_path(app=None):
    """EHIRE_MAIL_SECRET_FILE, else `mail-graph-secret` beside the SQLite file, else in the instance folder."""
    from flask import current_app
    from sqlalchemy.engine import make_url

    app = app or current_app
    configured = (app.config.get("EHIRE_MAIL_SECRET_FILE") or "").strip()
    if configured:
        return os.path.abspath(configured)
    folder = app.instance_path
    try:
        url = make_url(str(app.config.get("SQLALCHEMY_DATABASE_URI") or ""))
        if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
            database = url.database
            if not os.path.isabs(database):  # Flask-SQLAlchemy puts a relative SQLite file in the instance folder
                database = os.path.join(app.instance_path, database)
            folder = os.path.dirname(os.path.abspath(database))
    except Exception:  # noqa: BLE001  an odd URI falls back to the instance folder
        pass
    return os.path.join(folder, SECRET_FILE_NAME)


def read_secret(app=None):
    """Returns (secret, state). State is ok, missing, unsafe (group/world readable, or not a plain file) or unreadable."""
    path = secret_path(app)
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return "", "missing"
    except OSError:
        return "", "unreadable"
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
        return "", "unsafe"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            value = handle.read().rstrip("\r\n")
    except (OSError, ValueError):
        return "", "unreadable"
    return (value, "ok") if value else ("", "missing")


def write_secret(value, app=None):
    """Write the secret atomically: a temp file beside it (mode 0600), flushed, then os.replace."""
    path = secret_path(app)
    folder = os.path.dirname(path)
    temp = None
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=folder, prefix=".%s." % SECRET_FILE_NAME)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        temp = None
    except OSError as exc:
        raise SecretFileError("could not write the secret file (%s)" % type(exc).__name__) from None
    finally:
        if temp:
            try:
                os.unlink(temp)
            except OSError:
                pass


def remove_secret(app=None):
    """Delete the secret file. Returns True when there was one."""
    try:
        os.unlink(secret_path(app))
        return True
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise SecretFileError("could not remove the secret file (%s)" % type(exc).__name__) from None


# ------------------------------------------------------------------------------------------------ resolving
def _stored(field):
    return (get_setting(SETTING[field], "") or "").strip()


def resolve(environ=None, app=None):
    """Each value with where it comes from: {name: (value, source)}, source `page`, `env` or `missing`, plus
    `file_state` for the secret file. The secret value is in the result: for the backend only, never for a page."""
    env = os.environ if environ is None else environ
    out = {}
    for field in FIELDS:
        stored, from_env = _stored(field), (env.get(ENV[field]) or "").strip()
        out[field] = (stored, "page") if stored else (from_env, "env") if from_env else ("", "missing")
    secret, file_state = read_secret(app)
    from_env = (env.get(ENV["secret"]) or "").strip()
    out["secret"] = (secret, "page") if secret else (from_env, "env") if from_env else ("", "missing")
    out["file_state"] = file_state
    return out


def values(environ=None, app=None):
    """The four values for the Graph backend: {tenant, client_id, client_secret, sender}."""
    r = resolve(environ, app)
    return {"tenant": r["tenant"][0], "client_id": r["client_id"][0], "client_secret": r["secret"][0],
            "sender": r["sender"][0]}


def fingerprint(environ=None, app=None):
    """A short hash of the non-secret values, where each comes from and when the saved secret was set. It marks a
    passing test as belonging to these values. It holds no secret content (an environment secret changed by hand
    after a test is not noticed)."""
    r = resolve(environ, app)
    parts = [r[f][0] for f in FIELDS] + [r[f][1] for f in FIELDS] + [r["secret"][1], get_setting(SECRET_SET_AT, "")]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:32]


def complete(environ=None, app=None):
    r = resolve(environ, app)
    return all(r[k][0] for k in (*FIELDS, "secret"))


# ------------------------------------------------------------------------------------------------ settings rows
def put(key, value, user_id=None):
    """Write one setting row (the caller commits). An empty value is stored as an empty string."""
    row = db.session.get(Setting, key)
    if row is None:
        row = Setting(key=key)
        db.session.add(row)
    row.value, row.updated_by, row.updated_at = value, user_id, datetime.now(timezone.utc)


def mark_changed(user_id=None):
    """Values changed: the last passing test no longer counts."""
    put(TEST_OK, "", user_id)


def record_test(ok, error, user_id=None, app=None):
    put(TEST_OK, "1" if ok else "0", user_id)
    put(TEST_AT, datetime.now(timezone.utc).isoformat(), user_id)
    put(TEST_ERROR, "" if ok else (error or "")[:300], user_id)
    put(TEST_SIG, fingerprint(app=app) if ok else "", user_id)


def test_state(app=None):
    """none (never tested), passed, failed or stale (values changed since the last test)."""
    ok = get_setting(TEST_OK, "")
    if not get_setting(TEST_AT, ""):
        return "none"
    if ok == "1":
        return "passed" if get_setting(TEST_SIG, "") == fingerprint(app=app) else "stale"
    return "failed" if ok == "0" else "stale"


def expiry():
    """(date or None, days left or None). Days left is negative once past."""
    from .. import localtime

    text = get_setting(SECRET_EXPIRES, "") or ""
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return None, None
    return day, (day - localtime.today()).days
