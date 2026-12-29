"""Inbox (phase 2b) and listening (phase 3).

What comes in: public comments under SHSO posts, posts that tag or mention an SHSO account, and news items that
contain one of the listening keywords. Private messages are never read. Nothing here writes to a network: every call
is a GET, and a reply is written by a person on the network itself.

The Meta part is NOT TESTED against Meta: its documentation could not be read when this was written (17/12/2026).
The link check on the Settings screen says, for the real account, which of these reads Meta accepts. Collection from
Meta stays off until the administrator switches it on.
"""
import hashlib
import html
import json
import logging
import ipaddress
import re
import socket
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from urllib.parse import quote, unquote

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import audit, netstats
from .common import TZ
from .config import settings
from .db import now
from .models import Account, AppSetting, InboxItem

log = logging.getLogger("esocial.inbox")
RUN_KEY = "_inbox_run"  # last collection, shown on the listening screen
MAX_FEED = 2_000_000
OPEN = ("new", "progress", "referred")


def fold(text: str) -> str:
    """Lower case, no accents: «Οκυπυ», «ΟΚΥπΥ» and «οκυπυ» compare equal."""
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold().replace("ς", "σ")) if unicodedata.category(c) != "Mn")


def keywords() -> list[str]:
    words = settings.listen_keywords.split(",") + [settings.spokesperson_name]
    return list(dict.fromkeys(k for k in (fold(x.strip()) for x in words) if len(k) >= 3))


# Folded stems that place a headline in health care or with the Organisation. A news search answers loosely: asked for the
# Organisation on the TV channels' sites it returned Sigmalive's article on a US bill on microchip exports (29/12/2026).
HEALTH = ("οκυπυ", "okypy", "shso", "οργανισμοσ κρατικων", "υγει", "νοσοκομ", "νοσηλ", "ιατρ", "γιατρ", "ασθεν", "κλινικ", "φαρμακ", "χειρουργ",
          "επειγοντ", "ταεπ", "γεσυ", "οαυ", "εμβολ", "θεραπ", "καρκιν", "ογκολογ", "μαιευτ", "παιδιατρ", "καρδιολογ", "ψυχικ", "αιμοδοσ", "αιμοκαθαρ",
          "διαγνωσ", "τομογραφ", "εφημερ", "μεταμοσχ", "εντατικ", "μακαρει", "αθαλασσ", "health", "hospital", "patient", "doctor", "nurse")


def relevant(text: str, kws: list[str]) -> bool:
    """Does the headline concern health care or the Organisation, or hold one of the listening words whole?"""
    t = fold(text)
    return any(s in t for s in HEALTH) or bool(found(text, kws))


def topics() -> list[str]:
    """Words the listening screen can filter by. They do not bring items in; they sort what the keywords brought."""
    return list(dict.fromkeys(t.strip() for t in settings.listen_topics.split(",") if len(t.strip()) >= 3))[:40]


MAX_SEARCHES = 80   # keywords searched in the news
GROUP = 6           # keywords asked in one search, joined with OR: fewer requests, so the search service does not refuse them
ORG = ("οκυπυ", "okypy", "shso")
AGENT = "Mozilla/5.0 (compatible; eSocial; news reader)"
PAUSE = 1.5         # seconds between two news searches


# Folded stems that place a text in Cyprus: the Organisation, the country, its towns and its hospitals' own names.
CYPRUS = ("οκυπυ", "okypy", "shso", "οργανισμοσ κρατικων", "κυπρ", "cyprus", "λευκωσ", "λεμεσ", "λαρνακ", "παφο", "αμμοχωστ", "παραλιμν",
          "τροοδ", "κυπερουντ", "χρυσοχ", "μακαρει", "αθαλασσ", "γεσυ", "nicosia", "limassol", "larnaca", "paphos", "famagusta")
PLACE = "(Κύπρος OR Κύπρου OR Cyprus OR ΟΚΥπΥ OR Λευκωσία OR Λεμεσός OR Λάρνακα OR Πάφος)"   # added to the search for a word that could be anywhere


def specific(word: str) -> bool:
    """A keyword that names the Organisation or a place in Cyprus. One that does not («Κέντρα Υγείας») also finds news from Greece."""
    t = fold(word)
    return any(re.search(r"(?<!\w)" + re.escape(c), t) for c in CYPRUS)


# News sites of the Cypriot television channels (ΡΙΚ, ΑΝΤ1, Alpha, Omega, Sigma, TVOne). The addresses are written from memory,
# not checked against the sites. They always count as Cypriot outlets, whatever list is saved in Settings, and one search asks
# them alone for the Organisation, so what a channel writes up from its bulletin is found.
TV_SITES = ("riknews.com.cy", "rik.cy", "cybc.com.cy", "ant1live.com", "alphanews.live", "omegalive.com.cy", "sigmalive.com", "tvonenews.com.cy")


def outlets() -> list[str]:
    return list(TV_SITES) + [o for o in (re.sub(r"^(https?://)?(www\.)?", "", x.strip().lower()).split("/")[0] for x in settings.listen_outlets.split(",")) if "." in o]


# Folded word starts that place a headline outside Cyprus. A Cypriot outlet also carries news from Greece and the world:
# Sigmalive's «Ελλάδα: Υποχρεωτική χρήση μάσκας σε νοσοκομεία» was kept as if it were about our hospitals (29/12/2026).
ABROAD = ("ελλαδ", "ελλην", "αθην", "θεσσαλονικ", "αττικ", "κρητ", "πειραι", "ηπα", "αμερικ", "τραμπ", "βρεταν", "αγγλι", "γερμαν", "γαλλι", "ιταλι",
          "ισπανι", "τουρκ", "ρωσι", "ουκραν", "ισραηλ", "γαζα", "λιβαν", "συρια", "ιραν", "κινα", "κινεζ", "ινδια", "ιαπων", "αιγυπτ", "ευρωπαικη ενωση",
          "κομισιον", "που:", "παγκοσμι", "διεθν")
SECTIONS = ("/greece/", "/ellada/", "/international/", "/world/", "/kosmos/", "/diethni/")   # in a publisher's own link


def foreign(text: str, url: str = "") -> bool:
    """Published in Cyprus, yet about somewhere else: the link sits in a foreign-news section, or the headline names a place
    abroad and neither the Organisation nor a place in Cyprus."""
    head = fold(text)[:160]
    if any(s in head for s in CYPRUS):
        return False
    return any(s in (url or "").lower() for s in SECTIONS) or any(re.search(r"(?<!\w)" + re.escape(s), head) for s in ABROAD)


def cypriot(text: str, host: str) -> bool:
    """Is this article about Cyprus? Yes when a Cypriot outlet published it, or when its text names the Organisation or a place in Cyprus."""
    host = re.sub(r"^www\.", "", (host or "").lower())
    if host.endswith(".cy") or any(host == o or host.endswith("." + o) for o in outlets()):
        return True
    return specific(text)


def needle(topic: str) -> str:
    """A subject as it is looked for in an item: without the Organisation's name, which every item has anyway."""
    rest = " ".join(p for p in fold(topic).split() if p not in ORG)
    return rest or fold(topic)


def search_query(word: str) -> str:
    """How a keyword is asked of the news search. A name is asked as an exact phrase. A subject written with the Organisation's
    name ("Παράπονα ΟΚΥπΥ") is asked as: the Organisation's name exactly, and the subject loosely, so that «παραπόνων» is found too."""
    parts = word.split()
    org = [p for p in parts if fold(p) in ORG]
    rest = [p for p in parts if fold(p) not in ORG]
    return f'"{org[0]}" ' + " ".join(rest) if org and rest else '"' + word + '"'


def feed_list() -> list[str]:
    """The configured feeds, plus a Google News search for every keyword and for the spokesperson's name.
    So a word added to the keywords is also searched for: nobody has to build a feed address by hand."""
    out = settings.listen_feeds.split()
    asks = searches()
    if asks and settings.listen_tv_sites:
        asks.append("(ΟΚΥπΥ OR \"Γενικό Νοσοκομείο\") (" + " OR ".join("site:" + s for s in TV_SITES) + ")")
    for q in asks:
        out.append("https://news.google.com/rss/search?q=" + quote(q) + "&hl=el&gl=CY&ceid=CY:el")
    return list(dict.fromkeys(out))


def searches() -> list[str]:
    """The news searches for the keywords. Asking each word on its own made over fifty requests in a row and the search service
    refused some. Names go several to a search, joined with OR. One-word subjects of the Organisation share a search too."""
    words = list(dict.fromkeys(w.strip() for w in settings.listen_keywords.split(",") if len(w.strip()) >= 3))[:MAX_SEARCHES]
    names, single, multi = [], {}, []
    for w in words:
        org = [p for p in w.split() if fold(p) in ORG]
        rest = [p for p in w.split() if fold(p) not in ORG]
        if org and len(rest) == 1:
            single.setdefault(org[0], []).append(rest[0])
        elif org and rest:
            multi.append(search_query(w))
        else:
            names.append(w)
    # Could be anywhere: asked together with a place in Cyprus, and each result checked. A name in Latin letters only («SHSO»,
    # «OKYPY») is one of them: the same letters are an abbreviation in other countries, and the search also offers near spellings.
    wide = [n for n in names if not specific(n) or n.isascii()]
    names = [n for n in names if n not in wide]
    out = [" OR ".join(f'"{n}"' for n in names[i:i + GROUP]) for i in range(0, len(names), GROUP)]
    if settings.listen_cyprus_only:
        out += ["(" + " OR ".join(f'"{n}"' for n in wide[i:i + GROUP]) + ") " + PLACE for i in range(0, len(wide), GROUP)]
    else:
        out += [" OR ".join(f'"{n}"' for n in wide[i:i + GROUP]) for i in range(0, len(wide), GROUP)]
    for org, subs in single.items():
        for i in range(0, len(subs), GROUP + 2):
            part = subs[i:i + GROUP + 2]
            out.append(f'"{org}" ' + (part[0] if len(part) == 1 else "(" + " OR ".join(part) + ")"))
    out += multi
    if len(settings.spokesperson_name.strip()) >= 3:
        out.append('"' + settings.spokesperson_name.strip() + '"')
    return out


def matches(text: str, kws: list[str]) -> bool:
    t = fold(text)
    return any(re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", t) for k in kws)


def found(text: str, words: list[str]) -> list[str]:
    """The words, as written, that the text holds."""
    t = fold(text)
    return [w for w in words if len(fold(w)) >= 3 and re.search(r"(?<!\w)" + re.escape(fold(w)) + r"(?!\w)", t)]


def around(text: str, word: str, span: int = 160) -> str:
    """The stretch of the text around the word, so the reader sees why the article was kept."""
    m = re.search(re.escape(fold(word)), fold(text))
    if not m or len(fold(text)) != len(text):   # folding changed the length: positions would not line up
        return text[:span * 2].strip()
    a, b = max(0, m.start() - span), min(len(text), m.end() + span)
    return ("… " if a else "") + text[a:b].strip() + (" …" if b < len(text) else "")


MAX_PAGE = 3_000_000
MAX_READS = 60       # article pages read per collection, for feeds that give the headline only
_seen: dict[str, bool] = {}   # pages already read since the service started, so each article is read once


def check_url(url: str) -> str:
    """Refuses anything but a public https address: the server sits inside the Organisation's network."""
    m = re.fullmatch(r"https://([A-Za-z0-9.-]+)(:443)?(/\S*)?", url or "")
    host = m.group(1).lower().rstrip(".") if m else ""
    if not m or "." not in host or host.endswith((".local", ".internal", ".lan")) or re.fullmatch(r"[\d.]+", host):
        raise ValueError("only public https addresses")
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        infos = []   # the server may resolve names only through its proxy
    for i in infos:
        if not ipaddress.ip_address(i[4][0]).is_global:
            raise ValueError("only public https addresses")
    return host


def page_text(data: bytes) -> tuple[str, str]:
    """(title, readable text) of a web page."""
    doc = data[:MAX_PAGE].decode("utf-8", "replace")
    t = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', doc, re.I) or re.search(r"<title[^>]*>(.*?)</title>", doc, re.I | re.S)
    body = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header|aside|form)\b.*?</\1>", " ", doc)
    return plain(t.group(1) if t else "", 300), plain(body, 60000)


def read_page(url: str) -> tuple[str, str]:
    proxy = settings.net_proxy or settings.ai_proxy or None
    for _ in range(4):   # follow a few redirects, checking each address
        check_url(url)
        r = httpx.get(url, timeout=20, proxy=proxy, trust_env=not proxy, follow_redirects=False, headers={"User-Agent": "Mozilla/5.0 (compatible; eSocial)"})
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
            url = str(r.url.join(r.headers["location"]))
            continue
        r.raise_for_status()
        return page_text(r.content)
    raise ValueError("too many redirects")


def plain(markup: str, limit: int = 1500) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup or ""))).strip()[:limit]


def _when(value: str | None) -> datetime:
    if value:
        try:
            d = datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", value.replace("Z", "+00:00")))
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
        try:
            d = parsedate_to_datetime(value)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            pass
    return now()


AIR = ("tv", "radio")   # heard on air and logged by hand: eSocial cannot listen to a broadcast


def story(text: str) -> str:
    """One key per article, whichever way it reached us: the headline without the « - outlet» a news search adds, letters and
    digits only. The same article comes from several searches, from the outlet's own feed and from «Έλεγχος άρθρου», each
    under another id and link, so the id alone let it in twice and each copy got its own tone (Sigmalive, 29/12/2026)."""
    from .boardnote import headline
    head = headline(text)
    m = re.match(r"^(.*\S)\s+[-–|]\s+([^-–|]{2,40})$", head)
    if m and len(m.group(1)) >= 15:
        head = m.group(1)
    key = re.sub(r"[^0-9a-zα-ω]+", "", fold(head))
    return key[:90] if len(key) >= 20 else ""


def twin(db: Session, text: str, at: datetime, skip: int = 0) -> InboxItem | None:
    """The same article already stored, within ten days either side."""
    key = story(text)
    if not key:
        return None
    rows = db.scalars(select(InboxItem).where(InboxItem.kind == "news", InboxItem.source.notin_(AIR), InboxItem.received_at >= at - timedelta(days=10),
                                              InboxItem.received_at <= at + timedelta(days=10)).order_by(InboxItem.id).limit(1500)).unique().all()
    return next((r for r in rows if r.id != skip and story(r.text) == key), None)


def tidy(db: Session) -> int:
    """Doubles stored before this check existed: one copy stays, the others are closed with a note and take its tone. Nothing is deleted.
    The copy a person has worked on stays; else the one with the publisher's own link; else the first."""
    since = now() - timedelta(days=45)
    rows = db.scalars(select(InboxItem).where(InboxItem.kind == "news", InboxItem.source.notin_(AIR), InboxItem.received_at >= since).order_by(InboxItem.id).limit(3000)).unique().all()
    groups: dict[str, list[InboxItem]] = {}
    for r in rows:
        k = story(r.text)
        if k and not any("Διπλή εγγραφή" in (n.get("text") or "") for n in r.notes or []):   # a copy closed earlier is out of it
            groups.setdefault(k, []).append(r)
    done = 0
    for same in groups.values():
        if len(same) < 2:
            continue
        same.sort(key=lambda r: (r.status == "new" and r.tone_by != "user", "news.google." in (r.url or ""), r.id))
        keep = same[0]
        if not keep.tone:
            keep.tone, keep.tone_by = next(((r.tone, r.tone_by) for r in same[1:] if r.tone), ("", keep.tone_by))
        for r in same[1:]:
            if r.status != "new":
                continue   # someone worked on this copy too: leave it to them
            r.status, r.tone, r.tone_by = "closed", keep.tone, keep.tone_by
            r.notes = [*(r.notes or []), {"at": now().isoformat(), "by": "eSocial", "text": f"Διπλή εγγραφή του ίδιου άρθρου (#{keep.id}) / Duplicate of the same article (#{keep.id})"}]
            done += 1
    db.flush()
    return done


def add(db: Session, *, kind: str, source: str, external_id: str | None, text: str, url: str = "", author: str = "",
        network: str | None = None, account: Account | None = None, received_at: datetime | None = None) -> InboxItem | None:
    """Stores one item, once. Returns None when it is already there or has no text."""
    text = (text or "").strip()
    if not text:
        return None
    if external_id:
        external_id = external_id[:200]
        if db.scalar(select(InboxItem.id).where(InboxItem.source == source, InboxItem.external_id == external_id)):
            return None
    if kind == "news" and source not in AIR and twin(db, text, received_at or now()):
        return None   # the same article is here already, under another id
    it = InboxItem(kind=kind, source=source, external_id=external_id, text=text[:4000], url=(url or "")[:800], author=(author or "")[:200],
                   network=network, account_id=account.id if account else None, unit_key=account.unit_key if account else "central",
                   received_at=received_at or now(), notes=[])
    db.add(it)
    db.flush()
    return it


# ---------------- news feeds (RSS and Atom) ----------------
def parse_feed(data: bytes) -> list[dict]:
    """[{id, title, text, url, at}] from RSS 2.0 or Atom. A feed that declares entities is refused."""
    if len(data) > MAX_FEED or b"<!ENTITY" in data or b"<!DOCTYPE" in data:
        raise ValueError("feed refused: too large, or it declares a document type")
    root = ET.fromstring(data)
    local = lambda e: e.tag.rsplit("}", 1)[-1]  # noqa: E731
    out = []
    for e in root.iter():
        if local(e) not in ("item", "entry"):
            continue
        f: dict[str, str] = {}
        for c in e:
            name = local(c)
            if name == "source" and c.get("url"):
                f["source"] = c.get("url")   # a news search names the outlet that published the article
            elif name == "link" and c.get("href"):
                f.setdefault("link", c.get("href"))
            elif name not in f and (c.text or "").strip():
                f[name] = c.text.strip()
        url = f.get("link", "")
        title = plain(f.get("title", ""), 300)
        if not title or not url.startswith(("http://", "https://")):
            continue
        out.append({"id": f.get("guid") or f.get("id") or url, "title": title, "url": url, "source": re.sub(r"^https?://([^/]+).*$", r"\1", f.get("source", "")),
                    "text": plain(f.get("description") or f.get("summary") or f.get("content") or "", 800),
                    "at": _when(f.get("pubDate") or f.get("published") or f.get("updated"))})
    return out


def collect_feeds(db: Session) -> dict:
    kws, added, errors, asked, reads, abroad, other = keywords(), 0, [], 0, 0, 0, 0
    proxy = settings.net_proxy or settings.ai_proxy or None
    for feed in feed_list():
        host = re.sub(r"^https?://([^/]+).*$", r"\1", feed)
        searched = bool(re.match(r"^https://news\.google\.com/rss/search\?", feed))
        if searched and asked:
            time.sleep(PAUSE)   # many searches in a row: go gently on the search service
        asked += searched
        query = unquote(feed.split("q=")[1].split("&")[0]) if searched else ""
        label = host + (" [" + unquote(feed.split("q=")[1].split("&")[0])[:70] + "]" if searched else "")
        try:
            r = httpx.get(feed, timeout=20, proxy=proxy, trust_env=not proxy, follow_redirects=True, headers={"User-Agent": AGENT})
            if searched and r.status_code in (429, 500, 502, 503):   # asked too fast: wait and ask once more
                time.sleep(PAUSE * 4)
                r = httpx.get(feed, timeout=20, proxy=proxy, trust_env=not proxy, follow_redirects=True, headers={"User-Agent": AGENT})
            r.raise_for_status()
            entries = parse_feed(r.content)
        except httpx.HTTPStatusError as e:
            errors.append(f"{label}: HTTP {e.response.status_code}")
            continue
        except Exception as e:  # one feed that is down must not stop the others
            errors.append(f"{label}: {type(e).__name__}")
            continue
        for x in entries:
            body = x["title"] + (". " + x["text"] if x["text"] and x["text"] != x["title"] else "")
            # A search feed has already been filtered by the search itself, on the whole article. Its entries carry only the
            # headline, so checking the keywords again would drop every article that names the Organisation in its text only.
            key = "rss:" + hashlib.sha256(x["id"].encode()).hexdigest()[:40]
            if not searched and not matches(body, kws):
                # A publisher's own feed gives the headline only. Read the article once and look for the keywords in its text.
                recent = not x["at"] or x["at"] > now() - timedelta(days=3)
                if not settings.listen_read_pages or key in _seen or reads >= MAX_READS or not recent or not x["url"]:
                    continue
                reads += 1
                _seen[key] = True
                if len(_seen) > 20000:
                    _seen.clear()
                try:
                    text = read_page(x["url"])[1]
                except Exception:   # one page that cannot be read is not an error worth showing
                    continue
                hit = found(text, kws)
                if not hit:
                    continue
                body = x["title"] + ". " + around(text, hit[0])
            # Every entry is checked, also those of a search that asked for the Organisation by name: the search service answers
            # loosely and returned a Vietnamese site's article on health stations for «"ΟΚΥπΥ" Κέντρα Υγείας» (28/12/2026).
            # A search made only of exact names in quotes ("ΟΚΥπΥ" OR "Γενικό Νοσοκομείο Πάφου") is answered on the article's text and
            # is taken at its word, so an article that names us only in its text stays. Any other search is answered loosely.
            exact = bool(re.fullmatch(r'\s*"[^"]+"(\s+OR\s+"[^"]+")*\s*', query))
            if searched and not exact and settings.listen_relevant and not relevant(body, kws):
                other += 1   # the search returned it, yet its headline has nothing on health care or the Organisation
                continue
            if settings.listen_cyprus_only and (not cypriot(body, x.get("source") or ("" if searched else host)) or foreign(x["title"], x["url"])):
                abroad += 1   # published outside Cyprus and names neither the Organisation nor a place in Cyprus
                continue
            if add(db, kind="news", source="rss", external_id=key, text=body, url=x["url"], author=host, received_at=x["at"]):
                added += 1
    return {"added": added, "errors": errors, "abroad": abroad, "other": other}


# ---------------- Meta: comments under our posts, and posts that tag us (NOT TESTED) ----------------
def _account(db: Session, network: str, *needles) -> Account | None:
    rows = db.scalars(select(Account).where(Account.network == network, Account.active).order_by(Account.id)).all()
    for a in rows:
        if any(n and str(n).lower() in (a.url or "").lower() for n in needles):
            return a
    return rows[0] if rows else None


def collect_meta(db: Session) -> dict:
    token, added, errors = settings.meta_token, 0, []
    if not token:
        return {"added": 0, "errors": ["no Meta key"]}
    ok, j = netstats._get("/me/accounts", token, fields="id,name,access_token,instagram_business_account{id,username}", limit=50)
    if not ok:
        return {"added": 0, "errors": [str(j)]}

    def take(kind, ext, text, url, author, net, acc, at):
        nonlocal added
        if add(db, kind=kind, source="meta", external_id=ext, text=text, url=url or "", author=author or "", network=net, account=acc, received_at=_when(at)):
            added += 1

    for p in j.get("data", []):
        ptok = p.get("access_token") or token
        fb = _account(db, "fb", p.get("id"), p.get("name"))
        good, res = netstats._get(f"/{p['id']}/posts", ptok, fields="id,permalink_url,comments.limit(50){id,message,from,created_time,permalink_url}", limit=10)
        if good:
            for post in res.get("data", []):
                for c in (post.get("comments") or {}).get("data", []):
                    if (c.get("from") or {}).get("id") != p.get("id"):  # not our own replies
                        take("comment", "fbc:" + c["id"], c.get("message"), c.get("permalink_url") or post.get("permalink_url"), (c.get("from") or {}).get("name"), "fb", fb, c.get("created_time"))
        else:
            errors.append(f"Facebook comments: {res}")
        good, res = netstats._get(f"/{p['id']}/tagged", ptok, fields="id,message,from,created_time,permalink_url", limit=25)
        if good:
            for t in res.get("data", []):
                take("mention", "fbt:" + t["id"], t.get("message"), t.get("permalink_url"), (t.get("from") or {}).get("name"), "fb", fb, t.get("created_time"))
        else:
            errors.append(f"Facebook tags: {res}")
        ig = p.get("instagram_business_account")
        if not ig:
            continue
        iga = _account(db, "ig", ig.get("username"))
        good, res = netstats._get(f"/{ig['id']}/media", ptok, fields="id,permalink,comments.limit(50){id,text,username,timestamp}", limit=10)
        if good:
            for m in res.get("data", []):
                for c in (m.get("comments") or {}).get("data", []):
                    if c.get("username") != ig.get("username"):
                        take("comment", "igc:" + c["id"], c.get("text"), m.get("permalink"), c.get("username"), "ig", iga, c.get("timestamp"))
        else:
            errors.append(f"Instagram comments: {res}")
        good, res = netstats._get(f"/{ig['id']}/tags", ptok, fields="id,caption,username,timestamp,permalink", limit=25)
        if good:
            for t in res.get("data", []):
                take("mention", "igt:" + t["id"], t.get("caption"), t.get("permalink"), t.get("username"), "ig", iga, t.get("timestamp"))
        else:
            errors.append(f"Instagram tags: {res}")
    return {"added": added, "errors": [e[:200] for e in errors]}


# ---------------- tone ----------------
TONES = {"positive": "pos", "neutral": "neu", "negative": "neg"}


def rate(db: Session, batch: int = 20) -> int:
    """The assistant rates the tone of up to `batch` unrated items in one call. Only the text is sent, never the author.
    An item the assistant gives no usable answer for is marked as tried, so it is not sent again; an agent can still set it."""
    from . import ai

    if not (settings.tone_auto and settings.gateway_url):
        return 0
    rows = db.scalars(select(InboxItem).where(InboxItem.tone == "", InboxItem.tone_by == "").order_by(InboxItem.id.desc()).limit(batch)).unique().all()
    return rate_rows(db, rows, "tone", lambda r: r.text)


def rate_rows(db: Session, rows: list, action: str, text_of) -> int:
    """One call to the assistant for the rows given; each row has `tone` and `tone_by`. Used for the inbox, enquiries and statements."""
    from . import ai

    if not rows or not (settings.tone_auto and settings.gateway_url):
        return 0
    text = "\n".join(str(i) + ". " + re.sub(r"\s+", " ", text_of(r))[:600] for i, r in enumerate(rows, 1))
    try:
        answer = ai.run(action, text)["text"]
    except Exception as e:  # the assistant is down: try again on a later tick
        log.warning("tone rating failed: %s", type(e).__name__)
        return 0
    found = {int(n): TONES[w.lower()] for n, w in re.findall(r"(?m)^\s*(\d+)\s*[:.)-]\s*(positive|neutral|negative)\b", answer, re.I)}
    for i, r in enumerate(rows, 1):
        r.tone, r.tone_by = found.get(i, ""), "ai" if i in found else "tried"
    db.flush()
    return len(found)


# ---------------- run and retention ----------------
def last_run(db: Session) -> dict | None:
    row = db.get(AppSetting, RUN_KEY)
    try:
        return json.loads(row.value) if row else None
    except ValueError:
        return None


def collect(db: Session, feeds: bool = True, meta: bool = True) -> dict:
    """One collection. Returns and records {at, feeds: {...} | None, meta: {...} | None}."""
    prev = last_run(db) or {}
    out = {"at": now().isoformat(), "feeds": prev.get("feeds"), "meta": prev.get("meta")}
    if feeds:
        out["feeds"] = collect_feeds(db) if feed_list() else None
        tidy(db)
    if meta:
        out["meta"] = collect_meta(db) if settings.meta_collect else None
    row = db.get(AppSetting, RUN_KEY)
    if row:
        row.value, row.updated_at = json.dumps(out), now()
    else:
        db.add(AppSetting(key=RUN_KEY, value=json.dumps(out), updated_by="eSocial"))
    db.flush()
    return out


def purge(db: Session) -> int:
    """Answered and closed items older than the retention period are deleted. Open ones stay."""
    limit = now() - timedelta(days=30 * settings.inbox_keep_months)
    n = db.execute(delete(InboxItem).where(InboxItem.status.in_(("answered", "closed")), InboxItem.received_at < limit)).rowcount
    if n:
        audit.log(db, None, "inbox.purge", "inbox", None, None, {"deleted": n, "months": settings.inbox_keep_months}, actor="eSocial")
    return n


# ---------------- the spokesperson: daily brief and alert on a negative item ----------------
TONE_EL = {"pos": "θετικός", "neu": "ουδέτερος", "neg": "αρνητικός", "": "χωρίς βαθμολόγηση"}
BRIEF_KEY = "_brief_day"


def _lines(rows) -> str:
    out = []
    for r in rows:
        when = r.received_at.astimezone(TZ).strftime("%d/%m/%Y %H:%M")
        src = r.author or r.network or ""
        out.append(f"- [{TONE_EL.get(r.tone, '')}] {when}, {src}\n  {re.sub(chr(10), ' ', r.text)[:300]}\n  {r.url}")
    return "\n".join(out)


def send_brief(db: Session, at: datetime | None = None, force: bool = False) -> int | None:
    """One e-mail a day, at or after the set hour (Cyprus time): mentions and news of the last 24 hours, negative first.
    Returns the number of items sent, or None when it is not time, already sent today, or switched off."""
    from . import mailer

    at = at or now()
    local = at.astimezone(TZ)
    if not force and not (settings.brief_daily and settings.spokesperson_email and local.hour >= settings.brief_hour):
        return None
    if not settings.spokesperson_email:
        return None
    mark = db.get(AppSetting, BRIEF_KEY)
    day = local.date().isoformat()
    if not force and mark and mark.value == day:
        return None
    rows = db.scalars(select(InboxItem).where(InboxItem.kind.in_(("mention", "news")), InboxItem.status != "closed", InboxItem.received_at >= at - timedelta(hours=24))
                      .order_by(InboxItem.received_at.desc()).limit(200)).all()
    rows.sort(key=lambda r: {"neg": 0, "": 1, "neu": 2, "pos": 3}.get(r.tone, 1))
    n = {k: sum(1 for r in rows if r.tone == k) for k in ("neg", "neu", "pos")}
    head = (f"Τις τελευταίες 24 ώρες: {len(rows)} αναφορές και ειδήσεις για τον ΟΚΥπΥ. "
            f"Αρνητικές {n['neg']}, ουδέτερες {n['neu']}, θετικές {n['pos']}.")
    from . import spokes

    enq = spokes.enquiry_lines(db, at)
    body = head + ("\n\n" + _lines(rows) if rows else "\n\nΔεν βρέθηκε τίποτα νέο.") + ("\n\n" + enq if enq else "") + f"\n\nΌλες οι αναφορές: {settings.public_url}/#/spokes"
    mailer.send(db, settings.spokesperson_email, f"eSocial: ενημέρωση για τα μέσα, {local.strftime('%d/%m/%Y')}", body)
    if not force:
        if mark:
            mark.value, mark.updated_at = day, now()
        else:
            db.add(AppSetting(key=BRIEF_KEY, value=day, updated_by="eSocial"))
    db.flush()
    return len(rows)


def send_alerts(db: Session) -> int:
    """Tells the spokesperson once about each mention or news item rated negative in the last two days."""
    from . import mailer

    if not (settings.alert_negative and settings.spokesperson_email):
        return 0
    rows = db.scalars(select(InboxItem).where(InboxItem.kind.in_(("mention", "news")), InboxItem.status != "closed", InboxItem.tone == "neg", InboxItem.alerted_at.is_(None),
                                              InboxItem.received_at >= now() - timedelta(days=2)).order_by(InboxItem.received_at).limit(30)).all()
    if not rows:
        return 0
    subject = "eSocial: αρνητική αναφορά για τον ΟΚΥπΥ" if len(rows) == 1 else f"eSocial: {len(rows)} αρνητικές αναφορές για τον ΟΚΥπΥ"
    mailer.send(db, settings.spokesperson_email, subject, _lines(rows) + f"\n\nΔείτε τες στο eSocial: {settings.public_url}/#/listen")
    for r in rows:
        r.alerted_at = now()
    db.flush()
    return len(rows)
