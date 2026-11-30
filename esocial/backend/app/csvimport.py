"""Read a statistics CSV exported from a network (Meta Business Suite, LinkedIn, X, YouTube, TikTok...).

Networks rename their columns often, so the reader matches headers against lists of known
names (English and Greek) instead of fixed positions. Unknown columns are reported back,
never guessed. A file is either post-level (one row per post) or day-level (one row per day).
"""
import csv
import io
import re
from datetime import date, datetime

COLS = {
    "date": ["publish time", "date", "time", "created", "created date", "post created date", "posted", "post publish date",
             "video publish time", "day", "ημερομηνία", "ώρα δημοσίευσης", "ημερομηνία δημοσίευσης"],
    "ext_id": ["post id", "id", "tweet id", "video id", "content id", "content", "αναγνωριστικό ανάρτησης"],
    "label": ["title", "description", "post text", "caption", "message", "tweet text", "post title", "video title", "τίτλος", "περιγραφή", "κείμενο"],
    "permalink": ["permalink", "link", "url", "post link", "post url", "tweet permalink", "μόνιμος σύνδεσμος"],
    "reach": ["reach", "people reached", "viewers", "accounts reached", "members reached", "unique impressions", "απήχηση", "χρήστες που είδαν"],
    "impressions": ["impressions", "views", "video views", "εμφανίσεις", "προβολές"],
    "eng": ["engagements", "engagement", "total engagements", "interactions", "content interactions",
            "reactions, comments and shares", "αλληλεπιδράσεις"],
    "clicks": ["link clicks", "clicks", "total clicks", "url clicks", "κλικ σε συνδέσμους", "κλικ"],
    "followers": ["followers", "total followers", "page followers", "ακόλουθοι"],
}
ENG_PARTS = ["reactions", "likes", "likes and reactions", "comments", "shares", "saves", "reposts", "replies", "αντιδράσεις", "σχόλια", "κοινοποιήσεις"]
METRICS = ("reach", "impressions", "eng", "clicks", "followers")


class CsvError(ValueError):
    pass


def _decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1253"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    raise CsvError("The file is not readable text. Export it again as CSV.")


def _num(v: str) -> float | None:
    v = (v or "").strip().replace(" ", "").replace(" ", "")
    if not v or v in ("-", "--", "n/a", "N/A"):
        return None
    if v.endswith("%"):
        return None
    if re.fullmatch(r"-?\d{1,3}([,.]\d{3})+", v):  # 12,345 or 12.345: thousands separators
        v = re.sub(r"[,.]", "", v)
    else:
        v = v.replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return None


def _date_parts(v: str):
    v = (v or "").strip()
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", v)
    if m:
        return ("ymd", int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", v)
    if m:
        y = int(m[3])
        return ("amb", int(m[1]), int(m[2]), y + 2000 if y < 100 else y)
    return None


def parse(raw: bytes, date_format: str = "auto") -> dict:
    """Returns {level, rows[{date, ext_id, label, metrics{}}], date_from, date_to, totals, used, ignored, skipped, date_format}."""
    text = _decode(raw)
    lines = text.splitlines()
    if lines and lines[0].lower().startswith("sep="):
        lines = lines[1:]
    sample = "\n".join(lines[:10])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    table = [r for r in csv.reader(io.StringIO("\n".join(lines)), dialect) if any(c.strip() for c in r)]
    norm = lambda h: re.sub(r"\s+", " ", h.strip().lower())  # noqa: E731
    head_i = next((i for i, r in enumerate(table[:6]) if any(norm(c) in COLS["date"] for c in r)), None)
    if head_i is None:
        raise CsvError("No date column found. The file needs a column such as 'Date' or 'Publish time'.")
    header = [norm(c) for c in table[head_i]]
    col: dict[str, int] = {}
    for key, names in COLS.items():
        for n in names:  # the order of the list is the order of preference
            if n in header and header.index(n) not in col.values():
                col[key] = header.index(n)
                break
    parts = [i for i, h in enumerate(header) if h in ENG_PARTS] if "eng" not in col else []
    if not any(k in col for k in METRICS) and not parts:
        raise CsvError("No figures found. The file needs at least one of: reach, impressions, engagements, clicks, followers.")
    level = "post" if any(k in col for k in ("ext_id", "label", "permalink")) else "day"
    used = {k: table[head_i][i].strip() for k, i in col.items()}
    if parts:
        used["eng"] = " + ".join(table[head_i][i].strip() for i in parts)
    known = set(col.values()) | set(parts)
    ignored = [table[head_i][i].strip() for i in range(len(header)) if i not in known and header[i]]

    body = table[head_i + 1:]
    dates = [_date_parts(r[col["date"]]) if len(r) > col["date"] else None for r in body]
    if date_format == "auto":
        amb = [d for d in dates if d and d[0] == "amb"]
        if any(d[1] > 12 for d in amb):
            date_format = "dmy"
        elif any(d[2] > 12 for d in amb):
            date_format = "mdy"
        elif amb:
            raise CsvError("AMBIGUOUS_DATES")  # every day is 12 or lower: the user must say which comes first
        else:
            date_format = "ymd"
    rows, skipped = [], 0
    for r, d in zip(body, dates):
        if not d:
            skipped += 1  # total lines, notes, empty dates
            continue
        try:
            if d[0] == "ymd":
                day = date(d[1], d[2], d[3])
            else:
                day = date(d[3], d[2], d[1]) if date_format == "dmy" else date(d[3], d[1], d[2])
        except ValueError:
            skipped += 1
            continue
        cell = lambda k: r[col[k]].strip() if k in col and len(r) > col[k] else ""  # noqa: E731
        metrics = {k: v for k in METRICS if (v := _num(cell(k))) is not None}
        if parts:
            vals = [x for x in (_num(r[i]) for i in parts if len(r) > i) if x is not None]
            if vals:
                metrics["eng"] = sum(vals)
        if not metrics:
            skipped += 1
            continue
        rows.append({"date": day, "ext_id": (cell("ext_id") or cell("permalink"))[:120] or None,
                     "label": cell("label")[:300] or None, "metrics": metrics})
    if not rows:
        raise CsvError("No rows with a date and a figure were found.")
    totals = {k: sum(r["metrics"].get(k, 0) for r in rows) for k in METRICS if k != "followers" and any(k in r["metrics"] for r in rows)}
    return {"level": level, "rows": rows, "date_from": min(r["date"] for r in rows), "date_to": max(r["date"] for r in rows),
            "totals": totals, "used": used, "ignored": ignored, "skipped": skipped, "date_format": date_format}
