"""Reads one saved e-mail: an Outlook .msg (classic Outlook: drag the message to a folder, or File > Save As) or an .eml.

Only the subject, the sender, the date and the plain text are taken. Attachments are never opened.
The .msg reader is written here, with the standard library only, so that the server needs no new package:
a .msg is a compound file (the old Office container) whose top-level streams hold the message's properties.
"""
import email
import email.policy
import html
import re
import struct
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr, parsedate_to_datetime
from typing import Optional

MAX_BYTES = 25 * 1024 * 1024
CFB = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
END, FREE = 0xFFFFFFFE, 0xFFFFFFFF


class NotMail(ValueError):
    pass


def _streams(data: bytes, deep: bool = False, attach: bool = False) -> dict[str, bytes]:
    """The streams that sit directly under the root of a compound file, by name.
    With deep, also the streams one level down, as "storage/stream" (attachments are left out)."""
    if len(data) < 512 or data[:8] != CFB:
        raise NotMail("not a compound file")
    ss, mss = 1 << struct.unpack_from("<H", data, 0x1E)[0], 1 << struct.unpack_from("<H", data, 0x20)[0]
    n_fat, dir_start = struct.unpack_from("<I", data, 0x2C)[0], struct.unpack_from("<I", data, 0x30)[0]
    cutoff, mini_start = struct.unpack_from("<I", data, 0x38)[0], struct.unpack_from("<I", data, 0x3C)[0]
    difat_start, n_difat = struct.unpack_from("<I", data, 0x44)[0], struct.unpack_from("<I", data, 0x48)[0]
    if ss not in (512, 4096) or mss != 64:
        raise NotMail("unexpected sector size")

    def sector(n: int) -> bytes:
        o = (n + 1) * ss
        if o + ss > len(data) + ss - 1 and o >= len(data):
            raise NotMail("sector outside the file")
        return data[o:o + ss]

    difat = list(struct.unpack_from("<109I", data, 0x4C))
    nxt, guard = difat_start, 0
    while nxt not in (END, FREE) and guard < n_difat + 2:
        s = sector(nxt)
        vals = struct.unpack("<%dI" % (ss // 4), s.ljust(ss, b"\xff"))
        difat += vals[:-1]
        nxt, guard = vals[-1], guard + 1
    fat: list[int] = []
    for n in [d for d in difat if d not in (END, FREE)][:n_fat]:
        fat += struct.unpack("<%dI" % (ss // 4), sector(n).ljust(ss, b"\xff"))

    def chain(start: int, table: list[int], limit: int) -> list[int]:
        out, n = [], start
        while n not in (END, FREE) and n < len(table) and len(out) <= limit:
            out.append(n)
            n = table[n]
        return out

    def big(start: int, size: int) -> bytes:
        return b"".join(sector(n) for n in chain(start, fat, len(data) // ss + 1))[:size]

    directory = b"".join(sector(n) for n in chain(dir_start, fat, len(data) // ss + 1))
    ents = []
    for i in range(0, len(directory) - 127, 128):
        e = directory[i:i + 128]
        nlen = struct.unpack_from("<H", e, 0x40)[0]
        ents.append({"name": e[:max(0, min(nlen, 64) - 2)].decode("utf-16-le", "replace"), "type": e[0x42],
                     "left": struct.unpack_from("<I", e, 0x44)[0], "right": struct.unpack_from("<I", e, 0x48)[0], "child": struct.unpack_from("<I", e, 0x4C)[0],
                     "start": struct.unpack_from("<I", e, 0x74)[0], "size": struct.unpack_from("<Q", e, 0x78)[0] & 0xFFFFFFFF})
    if not ents or ents[0]["type"] != 5:
        raise NotMail("no root entry")
    mini = big(ents[0]["start"], ents[0]["size"])
    minifat: list[int] = []
    for n in chain(mini_start, fat, len(data) // ss + 1):
        minifat += struct.unpack("<%dI" % (ss // 4), sector(n).ljust(ss, b"\xff"))

    def small(start: int, size: int) -> bytes:
        return b"".join(mini[n * mss:(n + 1) * mss] for n in chain(start, minifat, len(mini) // mss + 1))[:size]

    out: dict[str, bytes] = {}
    todo, seen = [(ents[0]["child"], "")], set()
    while todo:   # the children of a storage form a binary tree linked by left and right
        i, pre = todo.pop()
        if i in (END, FREE) or i >= len(ents) or i in seen:
            continue
        seen.add(i)
        e = ents[i]
        todo += [(e["left"], pre), (e["right"], pre)]
        if e["type"] == 2 and e["size"] <= MAX_BYTES:
            out[pre + e["name"]] = small(e["start"], e["size"]) if e["size"] < cutoff else big(e["start"], e["size"])
        elif e["type"] == 1 and deep and not pre and (attach or not e["name"].startswith("__attach")):
            todo.append((e["child"], e["name"] + "/"))
    return out


def _msg(data: bytes) -> dict:
    st = _streams(data)
    return _msg_fields(st)


APPOINTMENT = bytes.fromhex("0220060000000000C000000000000046")   # the property set that holds a meeting's place and times


def _utf16(b: bytes) -> str:
    return b.decode("utf-16-le", "replace").rstrip("\x00").strip()


def _filetime(ft: int) -> Optional[datetime]:
    try:
        return datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=ft // 10) if ft else None
    except OverflowError:
        return None


def meeting(data: bytes) -> dict:
    """A meeting invitation saved from Outlook (.msg): what, where, when, who sent it and who was invited.
    Place and times are named properties: the name map says which property number each one has in this file."""
    st = _streams(data, deep=True)
    out = _msg_fields(st)
    ids: dict[int, int] = {}
    guids, ent = st.get("__nameid_version1.0/__substg1.0_00020102", b""), st.get("__nameid_version1.0/__substg1.0_00030102", b"")
    for off in range(0, len(ent) - 7, 8):
        lid, flags, idx = struct.unpack_from("<IHH", ent, off)
        g = (flags >> 1) - 3
        if not flags & 1 and 0 <= g and guids[g * 16:g * 16 + 16] == APPOINTMENT:
            ids[lid] = 0x8000 + idx
    times: dict[int, datetime] = {}
    props = st.get("__properties_version1.0", b"")
    for off in range(32, len(props) - 15, 16):
        ptype, pid = struct.unpack_from("<HH", props, off)
        if ptype == 0x0040:
            t = _filetime(struct.unpack_from("<Q", props, off + 8)[0])
            if t:
                times[pid] = t
    loc = ids.get(0x8208)
    out["place"] = _utf16(st.get(f"__substg1.0_{loc:04X}001F", b"")) if loc else ""
    out["starts_at"] = times.get(ids.get(0x820D, -1)) or times.get(0x0060)
    out["ends_at"] = times.get(ids.get(0x820E, -1)) or times.get(0x0061)
    out["is_meeting"] = "schedule.meeting" in _utf16(st.get("__substg1.0_001A001F", b"")).lower() or bool(out["starts_at"])
    people = []
    for k in sorted(k for k in st if k.startswith("__recip_version1.0_") and k.endswith("/__substg1.0_3001001F")):
        pre = k.rsplit("/", 1)[0] + "/__substg1.0_"
        mail = next((a for a in (_utf16(st.get(pre + t, b"")) for t in ("39FE001F", "5FF6001F", "3003001F")) if "@" in a and not a.startswith("/")), "")
        people.append({"name": _utf16(st[k])[:200], "email": mail[:200]})
    out["invited"] = people[:500]
    return out


def attachments(data: bytes) -> list[dict]:
    """The files attached to a message saved from Outlook (.msg): name and content. Pictures of the signature and other
    hidden attachments are left out, and so is anything that is not stored in the message itself (a link, an embedded message)."""
    st = _streams(data, deep=True, attach=True)
    out = []
    for pre in sorted({k.split("/")[0] for k in st if k.startswith("__attach_version1.0_")}):
        body = st.get(pre + "/__substg1.0_37010102")
        name = _utf16(st.get(pre + "/__substg1.0_3707001F", b"")) or _utf16(st.get(pre + "/__substg1.0_3704001F", b""))
        props, hidden, method = st.get(pre + "/__properties_version1.0", b""), False, 1
        for off in range(8, len(props) - 15, 16):
            pid = struct.unpack_from("<H", props, off + 2)[0]
            if pid == 0x7FFE:
                hidden = bool(props[off + 8])
            elif pid == 0x3705:
                method = struct.unpack_from("<I", props, off + 8)[0]
        if body and name and not hidden and method == 1 and not st.get(pre + "/__substg1.0_3712001F"):
            out.append({"name": re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name)[:200], "data": body})
    return out


def _msg_fields(st: dict[str, bytes]) -> dict:

    def text(pid: str) -> str:
        if f"__substg1.0_{pid}001F" in st:
            return st[f"__substg1.0_{pid}001F"].decode("utf-16-le", "replace").rstrip("\x00")
        if f"__substg1.0_{pid}001E" in st:
            raw = st[f"__substg1.0_{pid}001E"].rstrip(b"\x00")
            for enc in ("utf-8", "cp1253"):
                try:
                    return raw.decode(enc)
                except UnicodeDecodeError:
                    pass
            return raw.decode("latin-1")
        return ""

    if not any(k.startswith("__substg1.0_") for k in st):
        raise NotMail("not an Outlook message")
    headers = email.message_from_string(text("007D"), policy=email.policy.default) if text("007D") else None
    name = text("0C1A") or text("0042")
    addr = next((a for a in (text("5D01"), text("5D02"), text("0C1F"), text("0065")) if "@" in a), "")
    if headers is not None and (not addr or not name):
        hn, ha = parseaddr(str(headers.get("From", "")))
        name, addr = name or hn, addr or ha
    when = None
    props = st.get("__properties_version1.0", b"")
    for off in range(32, len(props) - 15, 16):   # 0E06 delivery time, 0039 time sent: FILETIME, 100 ns since 1601
        ptype, pid = struct.unpack_from("<HH", props, off)
        if ptype == 0x0040 and pid in (0x0E06, 0x0039):
            ft = struct.unpack_from("<Q", props, off + 8)[0]
            if ft:
                try:
                    when = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=ft // 10)
                except OverflowError:
                    pass
                if pid == 0x0E06:
                    break
    if when is None and headers is not None and headers.get("Date"):
        try:
            when = parsedate_to_datetime(str(headers["Date"]))
        except (TypeError, ValueError):
            pass
    body = text("1000")
    if not body.strip() and "__substg1.0_10130102" in st:
        body = _plain(st["__substg1.0_10130102"].decode("utf-8", "replace"))
    return {"subject": text("0037"), "from_name": name, "from_email": addr, "date": when, "body": body}


def _plain(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", markup)
    markup = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", markup)
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


def _eml(data: bytes) -> dict:
    m = email.message_from_bytes(data, policy=email.policy.default)
    if not (m.get("From") or m.get("Subject")):
        raise NotMail("not an e-mail")
    name, addr = parseaddr(str(m.get("From", "")))
    part = m.get_body(preferencelist=("plain", "html"))
    body = ""
    if part is not None:
        try:
            body = part.get_content()
        except (LookupError, UnicodeDecodeError):
            body = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        if part.get_content_type() == "text/html":
            body = _plain(body)
    when = None
    try:
        when = parsedate_to_datetime(str(m["Date"])) if m.get("Date") else None
    except (TypeError, ValueError):
        pass
    return {"subject": str(m.get("Subject", "")), "from_name": name, "from_email": addr, "date": when, "body": body}


def clean(s: str, limit: int) -> str:
    s = "".join(ch for ch in (s or "").replace("\r\n", "\n").replace("\r", "\n") if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r" ?\n ?", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()[:limit]


def docx_tables(data: bytes) -> list[list[list[str]]]:
    """The tables of a Word document: for each table its rows, for each row the text of its cells. Nothing but word/document.xml is opened."""
    import io
    import zipfile
    from xml.etree import ElementTree as ET
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        info = z.getinfo("word/document.xml")
    except (zipfile.BadZipFile, KeyError):
        raise NotMail("not a Word document")
    if info.file_size > 30 * 1024 * 1024:
        raise NotMail("too large")
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        root = ET.fromstring(z.read(info))
    except ET.ParseError:
        raise NotMail("not a Word document")
    text = lambda el: " ".join("".join(t.text or "" for t in p.iter(W + "t")) for p in el.iter(W + "p")).strip()  # noqa: E731
    return [[[text(c) for c in r.findall(W + "tc")] for r in t.findall(W + "tr")] for t in root.iter(W + "tbl")]


def _docx(data: bytes) -> str:
    """The text of a Word document: paragraphs of word/document.xml, nothing else is opened."""
    import io
    import zipfile
    from xml.etree import ElementTree as ET
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        info = z.getinfo("word/document.xml")
    except (zipfile.BadZipFile, KeyError):
        raise NotMail("not a Word document")
    if info.file_size > 30 * 1024 * 1024:   # a small file that unpacks to something huge is not a letter
        raise NotMail("too large")
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    out = []
    for para in ET.fromstring(z.read(info)).iter(W + "p"):
        line = "".join("\t" if n.tag == W + "tab" else "\n" if n.tag in (W + "br", W + "cr") else (n.text or "") for n in para.iter() if n.tag in (W + "t", W + "tab", W + "br", W + "cr"))
        out.append(line)
    return "\n".join(out)


def _pdf(data: bytes) -> str:
    """The text layer of a PDF, first 30 pages. A scanned page has no text and gives nothing."""
    import io
    try:
        from pypdf import PdfReader
    except ImportError:
        raise NotMail("NO_PDF_READER")
    r = PdfReader(io.BytesIO(data))
    if r.is_encrypted:
        raise NotMail("LOCKED")
    out = []
    for i, page in enumerate(r.pages):
        if i >= 30 or sum(map(len, out)) > 40000:
            break
        out.append(page.extract_text() or "")
    return "\n".join(out)


def parse(data: bytes, name: str = "") -> dict:
    """Subject, sender, date and text of a saved e-mail, or the text of a Word or PDF file. Raises NotMail for anything else."""
    if len(data) > MAX_BYTES:
        raise NotMail("too large")
    try:
        if data[:4] == b"PK\x03\x04" or data[:5] == b"%PDF-":
            text = clean(_docx(data) if data[:2] == b"PK" else _pdf(data), 20000)
            if not text:
                raise NotMail("NO_TEXT")
            first = next((ln.strip() for ln in text.splitlines() if len(ln.strip()) >= 4), "")
            stem = name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].rsplit(".", 1)[0].replace("_", " ").strip()
            d = {"subject": first if 4 <= len(first) <= 120 else stem or first[:120], "from_name": "", "from_email": "", "date": None, "body": text, "kind": "doc"}
        elif data[:8] == CFB:
            try:
                d = _msg(data)
            except NotMail:
                raise NotMail("OLD_DOC" if b"W\x00o\x00r\x00d\x00D\x00o\x00c\x00u\x00m\x00e\x00n\x00t" in data else "not an Outlook message")
        else:
            d = _eml(data)
    except NotMail:
        raise
    except Exception as e:   # a damaged file must never take the request down
        raise NotMail(str(e)[:100])
    d.setdefault("kind", "mail")
    if d["date"] is not None and d["date"].tzinfo is None:
        d["date"] = d["date"].replace(tzinfo=timezone.utc)
    d["subject"], d["body"] = clean(d["subject"], 300).replace("\n", " "), clean(d["body"], 20000)
    d["from_name"], d["from_email"] = clean(d["from_name"], 200).replace("\n", " ").strip("'\" "), clean(d["from_email"], 200)
    if not (d["subject"] or d["body"]):
        raise NotMail("empty message")
    return d
