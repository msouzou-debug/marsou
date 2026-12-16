"""Read a statistics file exported from a network (Meta Business Suite, LinkedIn, X, YouTube, TikTok...).

Networks rename their columns often, so the reader matches headers against lists of known
names (English and Greek) instead of fixed positions. Unknown columns are reported back,
never guessed. A table is either post-level (one row per post) or day-level (one row per day).

A file may be a CSV, an Excel workbook (.xlsx or .xls) with several sheets, or a zip of CSV files, as the
networks hand them out. parse_file() reads every sheet, merges the day-level ones into one table by date and
keeps the post-level one beside it. Checked against real exports of 15/12/2026: Facebook (workbook with a
sheet per chart), LinkedIn (.xls with "Metrics" and "All posts") and TikTok (zip with Overview.csv).
"""
import csv
import io
import re
import zipfile
from datetime import date, datetime
from zoneinfo import ZoneInfo

COLS = {
    "date": ["publish time", "date", "time", "created", "created date", "post created date", "posted", "post publish date",
             "video publish time", "day", "ημερομηνία", "ώρα δημοσίευσης", "ημερομηνία δημοσίευσης"],
    "ext_id": ["post id", "id", "tweet id", "video id", "content id", "content", "αναγνωριστικό ανάρτησης"],
    "label": ["title", "description", "post text", "caption", "message", "tweet text", "post title", "video title", "τίτλος", "περιγραφή", "κείμενο"],
    "permalink": ["permalink", "link", "url", "post link", "post url", "tweet permalink", "μόνιμος σύνδεσμος"],
    "reach": ["reach", "people reached", "viewers", "accounts reached", "members reached", "unique impressions", "post reach", "απήχηση", "χρήστες που είδαν"],
    "impressions": ["impressions", "views", "video views", "post views", "εμφανίσεις", "προβολές"],
    "eng": ["engagements", "engagement", "total engagements", "total engagement", "post engagements", "interactions", "content interactions",
            "reactions, comments and shares", "αλληλεπιδράσεις"],
    "clicks": ["link clicks", "clicks", "total clicks", "url clicks", "post clicks (all)", "post clicks", "κλικ σε συνδέσμους", "κλικ"],
    "followers": ["followers", "total followers", "page followers", "total page follows", "ακόλουθοι"],
}
ENG_PARTS = ["reactions", "likes", "likes and reactions", "comments", "shares", "saves", "reposts", "replies", "story replies", "social actions",
             "support", "celebrate", "love", "funny", "insightful",  # LinkedIn's other reactions, beside "likes"
             "post reactions", "post comments", "post shares", "αντιδράσεις", "σχόλια", "κοινοποιήσεις"]
# columns that together make one figure, when the single column is not in the table
SUMS = {"impressions": [["organic views", "paid views"]]}
METRICS = ("reach", "impressions", "eng", "clicks", "followers")
MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})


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
    m = re.fullmatch(r"([A-Za-z]{3,9})\.? (\d{1,2})(?:,? (\d{4}))?", v) or None  # "December 31": TikTok gives no year
    if m and m[1].lower() in MONTHS:
        return ("ymd", int(m[3]), MONTHS[m[1].lower()], int(m[2])) if m[3] else ("md", MONTHS[m[1].lower()], int(m[2]), 0)
    return None


def _years(dates: list, today: date) -> list:
    """Gives a year to dates that came without one. The rows are one run of days in time order (either way round),
    so the newest is the latest such day that is not in the future, and the year drops each time the month wraps."""
    idx = [i for i, d in enumerate(dates) if d and d[0] == "md"]
    if not idx:
        return dates
    seq = [dates[i] for i in idx]
    wraps_fwd = sum(1 for a, b in zip(seq, seq[1:]) if (b[1], b[2]) < (a[1], a[2]))
    wraps_back = sum(1 for a, b in zip(seq, seq[1:]) if (b[1], b[2]) > (a[1], a[2]))
    newest_last = wraps_fwd <= wraps_back
    order = idx[::-1] if newest_last else idx
    out, year, prev = list(dates), today.year, None
    for n, i in enumerate(order):
        _, mth, day, _ = dates[i]
        if n == 0:
            try:
                if date(year, mth, day) > today:
                    year -= 1
            except ValueError:
                pass
        elif (mth, day) > prev:
            year -= 1
        prev = (mth, day)
        out[i] = ("ymd", year, mth, day)
    return out


def _csv_table(raw: bytes) -> list[list[str]]:
    text = _decode(raw)
    lines = text.splitlines()
    if lines and lines[0].lower().startswith("sep="):
        lines = lines[1:]
    sample = "\n".join(lines[:10])
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    # only the separator is guessed: quoting is always the standard kind, or a post text with "quotes" inside breaks its row
    return [r for r in csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter, quotechar='"', doublequote=True) if any(c.strip() for c in r)]


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (datetime, date)):
        return v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat()
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return str(v)


def read_tables(raw: bytes, filename: str = "") -> list[tuple[str, list[list[str]]]]:
    """[(sheet name, rows of text cells)]. The kind of file is told from its first bytes, not from its name."""
    if raw[:4] == b"PK\x03\x04":
        try:
            names = zipfile.ZipFile(io.BytesIO(raw)).namelist()
        except zipfile.BadZipFile:
            raise CsvError("The file is damaged. Download it again from the network.")
        if "[Content_Types].xml" in names:  # .xlsx
            from openpyxl import load_workbook

            out = []
            for ws in load_workbook(io.BytesIO(raw), data_only=True).worksheets:
                rows = []
                for r in ws.iter_rows():
                    # a cell that only says "View post" carries the real address as its link
                    vals = [(c.hyperlink.target if c.hyperlink and c.hyperlink.target and not str(c.value or "").startswith("http") else _cell(c.value)) or "" for c in r]
                    if any(v.strip() for v in vals):
                        rows.append(vals)
                out.append((ws.title, rows))
            return out
        out = []
        z = zipfile.ZipFile(io.BytesIO(raw))
        for n in names:  # a zip of CSV files, as TikTok gives
            if n.lower().endswith((".csv", ".txt")) and not n.startswith("__MACOSX") and z.getinfo(n).file_size <= 20_000_000:
                out.append((n.rsplit("/", 1)[-1], _csv_table(z.read(n))))
        if not out:
            raise CsvError("The zip holds no CSV file.")
        return out
    if raw[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":  # .xls
        import xlrd

        try:
            book = xlrd.open_workbook(file_contents=raw)
        except Exception:
            raise CsvError("The Excel file could not be read. Save it again as .xlsx or CSV.")
        out = []
        for sh in book.sheets():
            rows = []
            for i in range(sh.nrows):
                vals = []
                for c in sh.row(i):
                    if c.ctype == xlrd.XL_CELL_DATE:
                        try:
                            vals.append(xlrd.xldate_as_datetime(c.value, book.datemode).isoformat(sep=" "))
                            continue
                        except Exception:
                            pass
                    vals.append(_cell(c.value))
                if any(v.strip() for v in vals):
                    rows.append(vals)
            out.append((sh.name, rows))
        return out
    return [(filename or "CSV", _csv_table(raw))]


def parse(raw: bytes, date_format: str = "auto", today: date | None = None) -> dict:
    """One CSV table. Returns {level, rows[{date, ext_id, label, metrics{}}], date_from, date_to, totals, used, ignored, skipped, date_format}."""
    return parse_table(_csv_table(raw), date_format, today)


def parse_file(raw: bytes, filename: str = "", date_format: str = "auto", today: date | None = None) -> dict:
    """Every sheet of the file. Returns {parts: [as parse(), plus sheets], skipped_sheets: [names]}.
    Day-level sheets become one part: for each day a figure taken from its own column wins over one added up
    from pieces, and after that the earlier sheet wins. Post-level sheets become one part too."""
    by_level: dict[str, list] = {"day": [], "post": []}
    skipped_sheets, amb = [], False
    tables = read_tables(raw, filename)
    for name, table in tables:
        if len(tables) > 1 and re.search(r"\bstor(y|ies)\b", name.lower()):
            skipped_sheets.append(name)  # stories are a separate count: their reach is not the account's or a post's
            continue
        try:
            part = parse_table(table, date_format, today)
        except CsvError as e:
            if str(e) == "AMBIGUOUS_DATES":
                amb = True
            skipped_sheets.append(name)
            continue
        by_level[part["level"]].append((name, part))
    if not by_level["day"] and not by_level["post"]:
        raise CsvError("AMBIGUOUS_DATES" if amb else "No sheet with a date column and figures was found in the file.")
    if amb:
        raise CsvError("AMBIGUOUS_DATES")
    parts = []
    if by_level["day"]:
        days: dict[date, dict] = {}
        rank: dict[tuple, int] = {}
        used, ignored, skipped = {}, [], 0
        for name, part in by_level["day"]:
            for k, v in part["used"].items():
                used.setdefault(k, v if len(by_level["day"]) == 1 else f"{name}: {v}")
            ignored += [c if len(by_level["day"]) == 1 else f"{name}: {c}" for c in part["ignored"]]
            skipped += part["skipped"]
            for r in part["rows"]:
                for m, v in r["metrics"].items():
                    score = 0 if m not in part["derived"] else 1
                    if (r["date"], m) not in rank or score < rank[(r["date"], m)]:
                        days.setdefault(r["date"], {})[m] = v
                        rank[(r["date"], m)] = score
        # a figure that is zero on every day was not collected by the report (a TikTok year before the account was
        # linked, for instance): storing it would show "0 followers" as if it were a count
        empty = {m for m in METRICS if any(m in v for v in days.values()) and not any(v.get(m) for v in days.values())}
        if empty and len(by_level["day"]) > 1:
            days = {d: {m: x for m, x in v.items() if m not in empty} for d, v in days.items()}
            days = {d: v for d, v in days.items() if v}
            used = {k: v for k, v in used.items() if k not in empty}
        rows = [{"date": d, "ext_id": None, "label": None, "metrics": m} for d, m in sorted(days.items())]
        if not rows:
            by_level["day"] = []
        if rows:
            parts.append(_summary("day", rows, used, ignored, skipped, by_level["day"][0][1]["date_format"], [n for n, _ in by_level["day"]]))
    if by_level["post"]:
        rows = [r for _, part in by_level["post"] for r in part["rows"]]
        first = by_level["post"][0][1]
        parts.append(_summary("post", rows, first["used"], first["ignored"], sum(p["skipped"] for _, p in by_level["post"]),
                              first["date_format"], [n for n, _ in by_level["post"]]))
    notes = sorted({n for lv in by_level.values() for _, p in lv for n in p["notes"]})
    for p in parts:
        p["notes"] = notes
    return {"parts": parts, "skipped_sheets": skipped_sheets}


def _summary(level, rows, used, ignored, skipped, date_format, sheets) -> dict:
    totals = {k: sum(r["metrics"].get(k, 0) for r in rows) for k in METRICS if k != "followers" and any(k in r["metrics"] for r in rows)}
    return {"level": level, "rows": rows, "date_from": min(r["date"] for r in rows), "date_to": max(r["date"] for r in rows),
            "totals": totals, "used": used, "ignored": ignored, "skipped": skipped, "date_format": date_format, "sheets": sheets, "notes": []}


META_TZ, LOCAL_TZ = "America/Los_Angeles", "Asia/Nicosia"


def parse_table(table: list[list[str]], date_format: str = "auto", today: date | None = None) -> dict:
    norm = lambda h: re.sub(r"\s+", " ", str(h).strip().lower())  # noqa: E731
    head_i = next((i for i, r in enumerate(table[:8]) if any(norm(c) in COLS["date"] for c in r)), None)
    if head_i is None:
        raise CsvError("No date column found. The file needs a column such as 'Date' or 'Publish time'.")
    header = [norm(c) for c in table[head_i]]
    # LinkedIn gives each figure three times: (organic), (sponsored), (total). Keep the total; where a figure
    # exists only as (organic), keep that one. The others are detail of a column already used.
    detail: set[int] = set()
    for i, h in enumerate(header):
        m = re.fullmatch(r"(.+) \((organic|sponsored|total)\)", h)
        if not m:
            continue
        if m[2] == "total" or (m[2] == "organic" and f"{m[1]} (total)" not in header):
            header[i] = m[1]
        else:
            detail.add(i)
    # Meta's content export (Business Suite): "Publish time" is written in Pacific time, ten hours behind Cyprus, and
    # "Views" is the figure Meta reports now; "Impressions" is the older count. Checked against the same posts in a
    # report made in Cyprus time on 15/12/2026.
    meta = "publish time" in header and ("page id" in header or "account id" in header) and "post id" in header
    col: dict[str, int] = {}
    for key, names in COLS.items():
        if meta and key == "impressions":
            names = ["views"] + names
        for n in names:  # the order of the list is the order of preference
            if n in header and header.index(n) not in col.values():
                col[key] = header.index(n)
                break
    parts = [i for i, h in enumerate(header) if h in ENG_PARTS and i not in detail] if "eng" not in col else []
    sums: dict[str, list[int]] = {}
    for key, groups in SUMS.items():
        for g in groups:
            if key not in col and all(n in header for n in g):
                sums[key] = [header.index(n) for n in g]
                break
    if not any(k in col for k in METRICS) and not parts and not sums:
        raise CsvError("No figures found. The file needs at least one of: reach, impressions, engagements, clicks, followers.")
    level = "post" if any(k in col for k in ("ext_id", "label", "permalink")) else "day"
    used = {k: table[head_i][i].strip() for k, i in col.items()}
    if parts:
        used["eng"] = " + ".join(table[head_i][i].strip() for i in parts)
    for key, idxs in sums.items():
        used[key] = " + ".join(table[head_i][i].strip() for i in idxs)
    known = set(col.values()) | set(parts) | detail | {i for v in sums.values() for i in v}
    ignored = [table[head_i][i].strip() for i in range(len(header)) if i not in known and header[i]]

    body = table[head_i + 1:]
    dates = [_date_parts(r[col["date"]]) if len(r) > col["date"] else None for r in body]
    dates = _years(dates, today or date.today())
    notes = []
    if meta:  # month first, with a time: move each from Pacific to Cyprus time, which changes the day for late-evening rows
        moved = []
        for r, d in zip(body, dates):
            m = re.match(r"\d{1,2}/\d{1,2}/\d{4} (\d{1,2}):(\d{2})", r[col["date"]].strip()) if d and d[0] == "amb" and len(r) > col["date"] else None
            if not m:
                moved.append(d)
                continue
            try:
                t = datetime(d[3], d[1], d[2], int(m[1]), int(m[2]), tzinfo=ZoneInfo(META_TZ)).astimezone(ZoneInfo(LOCAL_TZ))
                moved.append(("ymd", t.year, t.month, t.day))
            except ValueError:
                moved.append(None)
        if any(d and d[0] == "ymd" for d in moved):
            dates, notes = moved, ["meta_time"]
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
        for key, idxs in sums.items():
            vals = [x for x in (_num(r[i]) for i in idxs if len(r) > i) if x is not None]
            if vals:
                metrics[key] = sum(vals)
        if not metrics:
            skipped += 1
            continue
        rows.append({"date": day, "ext_id": (cell("ext_id") or cell("permalink"))[:120] or None,
                     "label": cell("label")[:300] or None, "metrics": metrics})
    if not rows:
        raise CsvError("No rows with a date and a figure were found.")
    out = _summary(level, rows, used, ignored, skipped, date_format, [])
    out["notes"] = notes
    out["derived"] = {"eng"} if parts else set()  # a figure added up from pieces gives way to one from its own column
    return out
