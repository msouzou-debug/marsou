"""Microsoft Graph: sending mail as the application, and reading a user's OneDrive / SharePoint files.

Mail uses the client-credentials flow with the application permission Mail.Send (the way eFinance sends
mail, per the owner). Files use the signed-in user's own delegated token (Files.Read.All), kept
encrypted in the database. NOT TESTED against the SHSO tenant: only against a stand-in in the tests.
"""
import base64
import hashlib
import tempfile
from datetime import timedelta

import httpx
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from .config import settings
from .db import now
from .models import User, UserToken

GRAPH = "https://graph.microsoft.com/v1.0"
FILE_SCOPE = "Files.Read.All"
MAX_MAIL_ATTACH = 3_000_000  # Graph's simple sendMail takes about 3 MB of attachments in one call
_app_token: dict = {}


def _authority() -> str:
    return f"https://login.microsoftonline.com/{settings.entra_tenant}/oauth2/v2.0/token"


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("graph-tokens:" + settings.secret_key).encode()).digest()))


# ---------------- mail as the application ----------------
def app_token() -> str:
    if _app_token.get("exp") and _app_token["exp"] > now():
        return _app_token["tok"]
    r = httpx.post(f"https://login.microsoftonline.com/{settings.graph_tenant}/oauth2/v2.0/token", timeout=20, trust_env=settings.ms_use_proxy,
                   data={"client_id": settings.graph_client, "client_secret": settings.graph_secret,
                         "grant_type": "client_credentials", "scope": "https://graph.microsoft.com/.default"})
    r.raise_for_status()
    j = r.json()
    _app_token.update(tok=j["access_token"], exp=now() + timedelta(seconds=int(j.get("expires_in", 3600)) - 120))
    return _app_token["tok"]


def send_mail(to: str, subject: str, body: str, attachments=None) -> list[str]:
    """Sends from the GRAPH_SEND_FROM mailbox, the way eFinance does: the whole message as raw MIME, base64-encoded,
    posted with Content-Type text/plain; success is HTTP 202. Microsoft caps such a request at about 4 MB, so
    attachments beyond ~3 MB in total are left out and named in the text. Returns the names left out."""
    from email.message import EmailMessage

    keep, left_out, total = [], [], 0
    for name, data, mime in attachments or []:
        if total + len(data) > MAX_MAIL_ATTACH:
            left_out.append(name)
            continue
        total += len(data)
        keep.append((name, data, mime))
    if left_out:
        body += "\n\n[Δεν επισυνάφθηκαν λόγω μεγέθους / not attached because of size: " + ", ".join(left_out) + "]"
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.graph_send_from, to, subject
    msg.set_content(body)
    for name, data, mime in keep:
        main, _, sub = mime.partition("/")
        msg.add_attachment(data, maintype=main, subtype=sub.split(";")[0] or "octet-stream", filename=name)
    r = httpx.post(f"{GRAPH}/users/{settings.graph_send_from}/sendMail", timeout=60, trust_env=settings.ms_use_proxy,
                   headers={"Authorization": "Bearer " + app_token(), "Content-Type": "text/plain"},
                   content=base64.b64encode(msg.as_bytes()))
    r.raise_for_status()
    return left_out


# ---------------- the signed-in user's files ----------------
def save_user_tokens(db: Session, user: User, tok: dict) -> None:
    """Called at sign-in. Tokens are encrypted with a key derived from SECRET_KEY and never leave the server."""
    if not tok.get("access_token"):
        return
    row = db.get(UserToken, user.id) or UserToken(user_id=user.id)
    f = _fernet()
    row.access_enc = f.encrypt(tok["access_token"].encode()).decode()
    row.refresh_enc = f.encrypt(tok["refresh_token"].encode()).decode() if tok.get("refresh_token") else None
    row.expires_at = now() + timedelta(seconds=int(tok.get("expires_in", 3600)) - 120)
    db.add(row)


def user_token(db: Session, user: User) -> str | None:
    row = db.get(UserToken, user.id)
    if not row:
        return None
    f = _fernet()
    if row.expires_at > now():
        return f.decrypt(row.access_enc.encode()).decode()
    if not row.refresh_enc:
        return None
    r = httpx.post(_authority(), timeout=20, trust_env=settings.ms_use_proxy, data={"client_id": settings.entra_client_id, "client_secret": settings.entra_client_secret,
                                                   "grant_type": "refresh_token", "refresh_token": f.decrypt(row.refresh_enc.encode()).decode(),
                                                   "scope": f"openid profile email offline_access {FILE_SCOPE}"})
    if r.status_code != 200:
        return None  # the user signs in again
    save_user_tokens(db, user, r.json())
    db.flush()
    return r.json()["access_token"]


def _item(i: dict) -> dict:
    ref = i.get("remoteItem") or i  # items shared with the user point at another drive
    return {"id": ref.get("id"), "drive": (ref.get("parentReference") or {}).get("driveId"), "name": i.get("name"), "size": ref.get("size", 0),
            "folder": "folder" in ref, "mime": (ref.get("file") or {}).get("mimeType", ""), "modified": i.get("lastModifiedDateTime")}


def list_files(token: str, where: str = "mine", folder: str = "", drive: str = "", q: str = "") -> list[dict]:
    """where = mine (the user's OneDrive) or shared (files shared with them, which covers SharePoint libraries)."""
    h = {"Authorization": "Bearer " + token}
    sel = "$select=id,name,size,folder,file,parentReference,remoteItem,lastModifiedDateTime&$top=100"
    if q:
        url = f"{GRAPH}/me/drive/root/search(q='{q.replace(chr(39), chr(39) * 2)}')?{sel}"
    elif folder and drive:
        url = f"{GRAPH}/drives/{drive}/items/{folder}/children?{sel}"
    elif where == "shared":
        url = f"{GRAPH}/me/drive/sharedWithMe?{sel}"
    else:
        url = f"{GRAPH}/me/drive/root/children?{sel}"
    r = httpx.get(url, headers=h, timeout=30, trust_env=settings.ms_use_proxy)
    r.raise_for_status()
    items = [_item(i) for i in r.json().get("value", [])]
    return sorted(items, key=lambda x: (not x["folder"], (x["name"] or "").lower()))


def download(token: str, drive: str, item: str, max_bytes: int):
    """Returns (temp file positioned at 0, name, mime, size). The file is read from Graph in pieces, never held in memory."""
    h = {"Authorization": "Bearer " + token}
    meta = httpx.get(f"{GRAPH}/drives/{drive}/items/{item}?$select=name,size,file", headers=h, timeout=30, trust_env=settings.ms_use_proxy)
    meta.raise_for_status()
    m = meta.json()
    if "file" not in m:
        raise ValueError("not a file")
    if int(m.get("size", 0)) > max_bytes:
        raise OverflowError("too large")
    tmp = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    size = 0
    with httpx.stream("GET", f"{GRAPH}/drives/{drive}/items/{item}/content", headers=h, timeout=None, follow_redirects=True, trust_env=settings.ms_use_proxy) as r:
        r.raise_for_status()
        for chunk in r.iter_bytes(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                raise OverflowError("too large")
            tmp.write(chunk)
    tmp.seek(0)
    return tmp, m["name"], (m.get("file") or {}).get("mimeType", "application/octet-stream"), size
