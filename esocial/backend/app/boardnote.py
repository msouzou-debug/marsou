"""The weekly note to the Board: «Ενημερωτικό σημείωμα αναφορικά με τα σημαντικότερα ζητήματα που απασχόλησαν τον Οργανισμό».

The spokesperson used to write it by hand every Thursday from the week's press. Here a draft is made from what the
listening collected in the week: the items are picked, put under the note's five headings and summarised. The assistant
does this when it is connected; otherwise fixed rules do, more roughly. The spokesperson corrects the draft and takes it
out as Word or PDF. Nothing goes to the Board from eSocial.
"""
import html
import io
import json
import logging
import re
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import ai, inbox
from .common import TZ
from .config import settings
from .db import now
from .models import BoardNote, InboxItem

log = logging.getLogger("esocial.boardnote")

CATS = ["Στρατηγικά θέματα / έργα", "Θέματα δημόσιας εικόνας και επικοινωνιακής διαχείρισης",
        "Εργασιακά ζητήματα και σχέσεις με Συνδικαλιστικές Οργανώσεις", "Υφιστάμενη κατάσταση Νοσηλευτηρίων / Υπηρεσιών",
        "Πολιτικές εξελίξεις / Κυβερνητικές αποφάσεις"]
HEAD = ["A/A", "Θέμα", "Υφιστάμενη Κατάσταση", "Επόμενες Ενέργειες", "Χρονοδιάγραμμα"]
NA = "Δ/Ε"
MAX_ITEMS, MAX_CANDIDATES, MAX_PAGES = 40, 45, 12
# the fallback when the assistant is not connected: the first heading whose words the headline holds, else public image
RULES = [(2, "καταγγελ παραπον επικρισ επικριν κατηγορ καταγγελλ διαμαρτυρ"),
         (3, "απεργ συντεχνι παγκυπρια συνδικ πασυδυ πασυκι πασυνο στασ εργασιας συλλογικ συμβασ προσληψ υποστελεχ"),
         (5, "υπουργ βουλ κυβερν οαυ γεσυ νομοσχεδ επιτροπη υγειας προεδρος της δημοκρατιας ελεγκτικ υπουργικο"),
         (4, "ταεπ κλιν πληροτ λοιμωξ γριπ κορονοϊ ασθενοφορ εφημερ χειρουργ λιστ αναμον προσελευσ"),
         (1, "εργα αναβαθμ εγκαινι νεα κλινικη επενδυ σχεδιασμ προγραμματισμ εξοπλισμ ανεγερσ στρατηγικ αυτονομησ")]


def dmy(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def title(n: BoardNote) -> str:
    return ("Ενημερωτικό σημείωμα αναφορικά με τα σημαντικότερα ζητήματα που απασχόλησαν τον Οργανισμό κατά την εβδομάδα "
            f"{dmy(n.week_start)} – {dmy(n.week_end)}")


def file_name(n: BoardNote, ext: str) -> str:
    return f"{n.week_end.strftime('%d.%m.%Y')} Ενημερωτικό εβδομαδιαίο σημείωμα.{ext}"


def outlet(it: InboxItem) -> tuple[str, str]:
    """(headline, where it was published). A news-search headline ends in « - the outlet»."""
    head = headline(it.text)
    host = re.sub(r"^www\.", "", it.author or "")
    m = re.match(r"^(.*\S)\s+[-–|]\s+([^-–|]{2,40})$", head)
    if m and len(m.group(1)) >= 15:
        return m.group(1).strip(), m.group(2).strip() if host.startswith("news.google") or not host else host
    return head, host


def headline(text: str) -> str:
    """The article's title out of a stored item, whole. An item holds the title, a full stop and then the feed's summary or a
    stretch of the article. The title itself may hold a full stop («Γεν. Νοσοκομείο»), so the first full stop is not the cut."""
    t = re.sub(r"\s+", " ", text or "").strip()
    for m in re.finditer(r"\. ", t):
        i, rest = m.start(), t[m.end():]
        if i >= 12 and (rest.startswith(t[:12]) or rest.startswith("…")):   # the summary repeats the title, or the article's stretch begins
            return t[:i].strip()
    for m in re.finditer(r"(\S+)\. (?=[A-ZΑ-ΩΆ-Ώ«“\"])", t):
        if m.start(1) >= 25 and len(m.group(1)) >= 5 and not m.group(1)[-1].isdigit():   # a sentence ends here, not an abbreviation
            return t[:m.end(1)].strip()
    return t[:300].rstrip(" .")


def candidates(db: Session, start: date, end: date, closed: bool = False) -> list[InboxItem]:
    """News and mentions of the week, criticism first, one per headline. An item closed on the listening screen is left out
    of the draft: closing it there is how the Press Office says it does not matter. It can still be added by hand."""
    a = datetime.combine(start, datetime.min.time(), TZ)
    b = datetime.combine(end + timedelta(days=1), datetime.min.time(), TZ)
    rows = db.scalars(select(InboxItem).where(InboxItem.kind.in_(("news", "mention")), InboxItem.received_at >= a, InboxItem.received_at < b)
                      .order_by(InboxItem.received_at.desc()).limit(400)).unique().all()
    seen, out = set(), []
    for it in sorted(rows, key=lambda r: {"neg": 0, "pos": 1}.get(r.tone, 2)):
        key = inbox.fold(outlet(it)[0])[:70]
        if key and key not in seen and (closed or it.status != "closed"):
            seen.add(key)
            out.append(it)
    return out[:MAX_CANDIDATES]


def _item(cat: int, head: str, text: str, its: list[InboxItem]) -> dict:
    """One row of the note. `its` are the press items behind it: the first gives the link and the time, all give the outlets."""
    names = list(dict.fromkeys(o for o in (outlet(i)[1] for i in its) if o))
    at = its[0].received_at.astimezone(TZ).strftime("%d/%m/%Y %H:%M") if its and its[0].received_at else ""
    return {"cat": cat if 1 <= cat <= 5 else 2, "title": head.strip()[:300], "text": text.strip()[:3000], "url": (its[0].url or "")[:800] if its else "",
            "outlet": ", ".join(names)[:200], "at": at, "next": NA, "when": NA, "src": [i.id for i in its][:10]}


def fill(db: Session, n: BoardNote) -> BoardNote:
    """Puts the outlet and the publication time on rows that lack them: from the press item behind the row, else the outlet
    from the link's address. Nobody types them. Rows of notes drafted before these fields existed are completed the same way."""
    items, changed = [dict(i) for i in n.items or []], False
    for i in items:
        if i.get("outlet") and i.get("at"):
            continue
        its = [x for x in (db.get(InboxItem, s) for s in i.get("src") or []) if x]
        if not its and i.get("url"):
            its = db.scalars(select(InboxItem).where(InboxItem.url == i["url"][:800]).limit(1)).all()
        got = _item(i.get("cat", 2), "", "", its) if its else {"outlet": "", "at": ""}
        host = re.sub(r"^https?://(www\.)?([^/]+).*$", r"\2", i.get("url") or "")
        new = {"outlet": i.get("outlet") or got["outlet"] or ("" if "news.google." in host or "/" in host else host), "at": i.get("at") or got["at"]}
        if new["outlet"] != (i.get("outlet") or "") or new["at"] != (i.get("at") or ""):
            i.update(new)
            changed = True
    if changed:
        n.items = items
        db.flush()
    return n


def link_text(url: str) -> str:
    """What the link reads as. A publisher's address is shown as it is. A news-search link is some 300 characters of code:
    it filled three lines of every row and pushed the PDF to three articles a page, so it is shown as a short label."""
    return url if len(url) <= 110 else "Άνοιγμα του δημοσιεύματος"


def source_line(i: dict) -> str:
    """«Πηγή: Philenews, 27/12/2026 14:35» under the summary: where and when the article was published."""
    parts = [p for p in ((i.get("outlet") or "").strip(), (i.get("at") or "").strip()) if p]
    return "Πηγή: " + ", ".join(parts) if parts else ""


def by_rules(rows: list[InboxItem]) -> list[dict]:
    out = []
    for it in rows[:15]:
        head, where = outlet(it)
        folded = inbox.fold(head)
        cat = next((c for c, words in RULES if any(w in folded for w in words.split())), 2)
        out.append(_item(cat, head, f"Δημοσιεύθηκε{' στο «' + where + '»' if where else ''}: {head}.", [it]))
    return out


def by_assistant(rows: list[InboxItem], start: date, end: date) -> list[dict] | None:
    """None when the assistant is not connected or its answer cannot be used. `why` then says which, for the screen."""
    why.clear()
    if not settings.gateway_url:
        return None
    if not rows:
        why.append("none")
        return None
    lines, pages = [], 0
    for n, it in enumerate(rows, 1):
        head, where = outlet(it)
        body = ""
        if pages < MAX_PAGES and it.url and "news.google." not in it.url:   # a search link leads to a redirect page, not to the article
            pages += 1
            try:
                body = inbox.read_page(it.url)[1][:1800]
            except Exception:
                body = ""
        tone = {"neg": "αρνητικός", "pos": "θετικός", "neu": "ουδέτερος"}.get(it.tone, "")
        lines.append(f"[{n}] ΜΕΣΟ: {where or '-'}{' | ΤΟΝΟΣ: ' + tone if tone else ''}\nΤΙΤΛΟΣ: {head}" + (f"\nΚΕΙΜΕΝΟ: {body}" if body else ""))
    prompt = (f"ΕΒΔΟΜΑΔΑ: {dmy(start)} – {dmy(end)}\n\nΕΝΟΤΗΤΕΣ:\n" + "\n".join(f"{i}. {c}" for i, c in enumerate(CATS, 1))
              + "\n\nΔΗΜΟΣΙΕΥΜΑΤΑ ΤΗΣ ΕΒΔΟΜΑΔΑΣ:\n\n" + "\n\n".join(lines))
    import httpx
    try:
        answer = ai.run("board_note", prompt)["text"]
    except httpx.HTTPStatusError as e:   # the service answered with a refusal: keep its code and its own short reason, never the key
        try:
            said = str(e.response.json().get("error", {}).get("message", ""))[:200]
        except Exception:
            said = ""
        why.append(f"http {e.response.status_code}" + (": " + said if said else ""))
        return None
    except httpx.TimeoutException:
        why.append("timeout")
        return None
    except Exception as e:
        why.append("network " + type(e).__name__)
        return None
    try:
        data = json.loads(answer[answer.index("["):answer.rindex("]") + 1])
    except Exception:
        log.warning("board note: the assistant's answer could not be read: %s", answer[:300])
        why.append("unreadable")
        return None
    out = []
    for d in data if isinstance(data, list) else []:
        try:
            ns = [int(x) for x in (d["n"] if isinstance(d["n"], list) else [d["n"]]) if 1 <= int(x) <= len(rows)]
            if ns and str(d["text"]).strip():   # the subject is the article's own title, never the assistant's wording
                out.append(_item(int(d["cat"]), outlet(rows[ns[0] - 1])[0], str(d["text"]), [rows[x - 1] for x in ns]))
        except (KeyError, TypeError, ValueError):
            continue
    if not out:
        why.append("empty")
    return out[:MAX_ITEMS] or None


why: list[str] = []   # why the last draft was not written by the assistant; empty when it was, or when it is not connected


def week(end: date) -> tuple[date, date]:
    return end - timedelta(days=7), end


def generate(db: Session, end: date, who: str, replace: bool = False) -> BoardNote:
    """Makes the draft for the week that ends on `end`. An existing note is rewritten only when asked."""
    start, end = week(end)
    note = db.scalar(select(BoardNote).where(BoardNote.week_end == end))
    if note and not replace:
        return note
    rows = candidates(db, start, end)
    items = by_assistant(rows, start, end)
    made = "ai" if items is not None else "rules"
    items = sorted(items if items is not None else by_rules(rows), key=lambda i: i["cat"])
    if note:
        note.items, note.made_by, note.edited, note.status, note.updated_by, note.updated_at = items, made, False, "draft", who, now()
    else:
        note = BoardNote(week_start=start, week_end=end, items=items, made_by=made, edited=False, updated_by=who)
        db.add(note)
    db.flush()
    return note


def auto(db: Session, at: datetime | None = None) -> BoardNote | None:
    """On the set weekday, at or after the set hour (Cyprus time), once: make the week's draft and send it to the spokesperson."""
    from . import mailer

    local = (at or now()).astimezone(TZ)
    if not settings.board_note or local.weekday() != settings.board_note_day or local.hour < settings.board_note_hour:
        return None
    if db.scalar(select(BoardNote.id).where(BoardNote.week_end == local.date())):
        return None
    note = generate(db, local.date(), "eSocial")
    to = settings.spokesperson_email.strip()
    if to:
        body = (f"Καλημέρα,\n\nΤο προσχέδιο του εβδομαδιαίου σημειώματος για το Διοικητικό Συμβούλιο ({dmy(note.week_start)} – {dmy(note.week_end)}) είναι έτοιμο, "
                f"με {len(note.items)} θέματα από την Παρακολούθηση αναφορών. Επισυνάπτεται σε Word.\n\n"
                "Είναι προσχέδιο: ελέγξτε τα θέματα, τις περιλήψεις και τις στήλες «Επόμενες Ενέργειες» και «Χρονοδιάγραμμα» πριν το στείλετε. "
                f"Μπορείτε να το διορθώσετε και στο eSocial:\n{settings.public_url}/#/spokes/bn\n\neSocial")
        mailer.send(db, to, f"Προσχέδιο: εβδομαδιαίο σημείωμα ΔΣ {dmy(note.week_end)}", body,
                    attachments=[(file_name(note, "docx"), docx(note), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")])
        note.mailed_at = now()
    db.flush()
    return note


# ---------------- Word: written by hand, python-docx is not on the server ----------------
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
COLS = [568, 2217, 8517, 2018, 1828]   # as in the Press Office's own document, A4 landscape
FILL = "D9E2F3"
LOGO = Path(__file__).parent / "static" / "okypy_logo_full.png"


def _logo() -> bytes | None:
    try:
        from PIL import Image
        im = Image.open(LOGO).convert("RGBA")
        im.thumbnail((520, 520))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        return None


def _run(text: str, bold: bool = False, size: int = 20, extra: str = "") -> str:
    parts = html.escape(text or "").split("\n")
    body = "<w:br/>".join(f'<w:t xml:space="preserve">{p}</w:t>' for p in parts)
    return f'<w:r><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>{"<w:b/>" if bold else ""}{extra}<w:sz w:val="{size}"/><w:szCs w:val="{size}"/></w:rPr>{body}</w:r>'


def _par(inner: str, align: str = "", after: int = 60) -> str:
    jc = '<w:jc w:val="%s"/>' % align if align else ""
    return f'<w:p><w:pPr><w:spacing w:before="40" w:after="{after}"/>{jc}</w:pPr>{inner}</w:p>'


def _cell(width: int, inner: str, fill: bool = False, span: int = 1) -> str:
    grid = '<w:gridSpan w:val="%d"/>' % span if span > 1 else ""
    shade = '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % FILL if fill else ""
    return f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{grid}{shade}</w:tcPr>{inner}</w:tc>'


def docx(n: BoardNote) -> bytes:
    links: list[str] = []

    def link(url: str) -> str:
        links.append(url)
        return (f'<w:hyperlink r:id="rLink{len(links)}" w:history="1">'
                + _run(link_text(url), extra='<w:color w:val="0563C1"/><w:u w:val="single"/>') + "</w:hyperlink>")

    rows = ['<w:tr><w:trPr><w:tblHeader/></w:trPr>' + "".join(_cell(w, _par(_run(h, True), "center"), True) for w, h in zip(COLS, HEAD)) + "</w:tr>"]
    num = 0
    for c, name in enumerate(CATS, 1):
        rows.append("<w:tr>" + _cell(sum(COLS), _par(_run(name, True)), True, 5) + "</w:tr>")
        mine = [i for i in n.items if i.get("cat") == c]
        for i in mine:
            num += 1
            state = (_par(_run(i.get("text", "")), "both") + (_par(_run(source_line(i), size=18, extra="<w:i/>")) if source_line(i) else "")
                     + (_par(link(i["url"])) if i.get("url") else ""))
            rows.append("<w:tr>" + _cell(COLS[0], _par(_run(str(num)), "center")) + _cell(COLS[1], _par(_run(i.get("title", ""), True)))
                        + _cell(COLS[2], state) + _cell(COLS[3], _par(_run(i.get("next") or NA))) + _cell(COLS[4], _par(_run(i.get("when") or NA))) + "</w:tr>")
        if not mine:
            rows.append("<w:tr>" + "".join(_cell(w, _par("")) for w in COLS) + "</w:tr>")
    border = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="7F7F7F"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    table = (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(COLS)}" w:type="dxa"/><w:tblBorders>{border}</w:tblBorders><w:tblLayout w:type="fixed"/>'
             '<w:tblCellMar><w:left w:w="90" w:type="dxa"/><w:right w:w="90" w:type="dxa"/></w:tblCellMar></w:tblPr>'
             "<w:tblGrid>" + "".join('<w:gridCol w:w="%d"/>' % w for w in COLS) + "</w:tblGrid>" + "".join(rows) + "</w:tbl>")
    logo = _logo()
    body = (_par(_run(title(n), True, 24), "center", 200) + table
            + "<w:sectPr>" + ('<w:headerReference w:type="default" r:id="rHead"/>' if logo else "") + '<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
            '<w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="720" w:header="500" w:footer="500" w:gutter="0"/></w:sectPr>')
    rels = "".join(f'<Relationship Id="rLink{k}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="{html.escape(u, quote=True)}" TargetMode="External"/>'
                   for k, u in enumerate(links, 1))
    if logo:
        rels += '<Relationship Id="rHead" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>'
    pic = ('<w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" distT="0" distB="0" distL="0" distR="0">'
           '<wp:extent cx="1260000" cy="786000"/><wp:docPr id="1" name="logo" descr="ΟΚΥπΥ"/>'
           '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
           '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="1" name="logo.png"/><pic:cNvPicPr/></pic:nvPicPr>'
           '<pic:blipFill><a:blip r:embed="rLogo"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
           '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="1260000" cy="786000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
           '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", head + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Default Extension="png" ContentType="image/png"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                   '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                   + ('<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>' if logo else "") + "</Types>")
        z.writestr("_rels/.rels", head + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", head + f"<w:document {W}><w:body>{body}</w:body></w:document>")
        z.writestr("word/_rels/document.xml.rels", head + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>' + rels + "</Relationships>")
        z.writestr("word/styles.xml", head + f'<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/><w:sz w:val="20"/>'
                   '<w:szCs w:val="20"/><w:lang w:val="el-GR"/></w:rPr></w:rPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>')
        if logo:
            z.writestr("word/header1.xml", head + f"<w:hdr {W}><w:p>{pic}</w:p></w:hdr>")
            z.writestr("word/_rels/header1.xml.rels", head + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rLogo" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/logo.png"/></Relationships>')
            z.writestr("word/media/logo.png", logo)
    return buf.getvalue()


def pdf(n: BoardNote) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from .reports import _pdf_font

    reg, bold = _pdf_font()
    fill, grey = colors.HexColor("#" + FILL), colors.HexColor("#7F7F7F")
    P = lambda name, **k: ParagraphStyle(name, fontName=k.pop("font", reg), fontSize=k.pop("size", 9), leading=k.pop("lead", 12), **k)  # noqa: E731
    body, strong, mid, head = P("b", alignment=4), P("s", font=bold), P("m", alignment=1), P("h", font=bold, size=12, lead=16, alignment=1)
    esc = lambda t: html.escape(t or "").replace("\n", "<br/>")  # noqa: E731
    data = [[Paragraph(f"<b>{h}</b>", P("th" + h, font=bold, alignment=1)) for h in HEAD]]
    style = [("GRID", (0, 0), (-1, -1), 0.5, grey), ("BACKGROUND", (0, 0), (-1, 0), fill), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    num = 0
    for c, name in enumerate(CATS, 1):
        style += [("SPAN", (0, len(data)), (-1, len(data))), ("BACKGROUND", (0, len(data)), (-1, len(data)), fill)]
        data.append([Paragraph(esc(name), strong), "", "", "", ""])
        mine = [i for i in n.items if i.get("cat") == c]
        for i in mine:
            num += 1
            url = i.get("url") or ""
            state = [Paragraph(esc(i.get("text", "")), body)]
            if source_line(i):
                state.append(Paragraph("<i>" + esc(source_line(i)) + "</i>", P("src" + str(num), size=8, lead=11)))
            if url:
                state.append(Paragraph(f'<link href="{html.escape(url, quote=True)}" color="#0563C1"><u>{esc(link_text(url))}</u></link>', P("u" + str(num), size=8, lead=10, wordWrap="CJK")))
            data.append([Paragraph(str(num), mid), Paragraph(esc(i.get("title", "")), strong), state, Paragraph(esc(i.get("next") or NA), body), Paragraph(esc(i.get("when") or NA), body)])
        if not mine:
            data.append(["", "", "", "", ""])
    width = landscape(A4)[0] - 24 * mm
    table = Table(data, colWidths=[width * w / sum(COLS) for w in COLS], repeatRows=1)
    table.setStyle(TableStyle(style))
    story = []
    if LOGO.exists():
        im = Image(str(LOGO), width=30 * mm, height=30 * mm * 1065 / 1707)
        im.hAlign = "LEFT"
        story.append(im)
    story += [Spacer(1, 4), Paragraph(esc(title(n)), head), Spacer(1, 8), table]
    buf = io.BytesIO()
    from reportlab.pdfgen import canvas as rl_canvas

    class Numbered(rl_canvas.Canvas):
        """«Σελίδα 1 από 3» at the foot of every page, so nobody takes the first page for the whole note."""
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            for state in self._pages:
                self.__dict__.update(state)
                self.setFont(reg, 8)
                self.drawRightString(landscape(A4)[0] - 12 * mm, 6 * mm, f"Σελίδα {self._pageNumber} από {len(self._pages)}")
                super().showPage()
            super().save()

    SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=10 * mm, bottomMargin=12 * mm,
                      title=title(n), author="ΟΚΥπΥ", lang="el").build(story, canvasmaker=Numbered)
    return buf.getvalue()
