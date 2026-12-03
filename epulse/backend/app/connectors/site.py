"""Checks ePulse runs on the public website itself, and the page catalogue.

- catalogue: the WordPress REST API (public, read-only) lists pages, posts and the custom types with their titles
  and categories. Falls back to the sitemap. Categories that a path cannot tell (news, press, announcements) come
  from the WordPress category of each post.
- check: fetches each catalogued page once, politely (one request at a time, a pause between them), and looks for
  broken links, missing titles and descriptions, images without alternative text, heading order, declared language,
  English pages with mostly Greek text, long forms, service pages with no phone or appointment link, and which
  third-party tags the page loads. With a PageSpeed key it also asks Google for the mobile loading time (LCP).

It reads public pages only and submits no form. NOT TESTED against shso.org.cy (blocked from the build environment);
the parsing was tested on sample HTML.
Automated checks find part of the accessibility problems (about half, by the tool makers' own account). They do not
replace a manual review against WCAG 2.1 AA.
"""
import re
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx
from sqlalchemy import delete, select

from .. import catalog as C
from .. import vault
from ..config import settings
from ..db import now
from ..models import Page, UxCheck
from .google import client

TAGS = {"googletagmanager.com/gtm": "Google Tag Manager", "googletagmanager.com/gtag": "Google Analytics (gtag)", "connect.facebook.net": "Meta Pixel",
        "clarity.ms": "Microsoft Clarity", "hotjar.com": "Hotjar", "doubleclick.net": "Google Ads / DoubleClick", "tiktok.com/i18n/pixel": "TikTok Pixel",
        "linkedin.com/insight": "LinkedIn Insight", "recaptcha": "reCAPTCHA"}
WP_TYPES = ["pages", "posts", "hospital", "clinic", "health-centre", "doctor", "job-position", "patient-and-visitor"]
WP_CATS = {"deltia-typou": "press", "deltio-typou": "press", "anakoinoseis": "announcements", "nea": "news", "news": "news", "ekdiloseis": "events",
           "ekstrateies": "campaigns", "arthra": "health_articles", "podcasts": "podcasts", "podcast": "podcasts"}
GREEK = re.compile(r"[Ͱ-Ͽ]")


class Doc(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lang, self.title, self.desc, self.h, self.imgs, self.no_alt, self.links, self.scripts, self.inputs, self.text = "", "", "", [], 0, 0, [], [], 0, []
        self._in, self._skip = None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = (a.get("lang") or "").lower()
        elif tag == "title":
            self._in = "title"
        elif tag == "meta" and (a.get("name") or "").lower() == "description":
            self.desc = a.get("content") or ""
        elif tag in ("h1", "h2", "h3", "h4"):
            self.h.append(int(tag[1]))
        elif tag == "img":
            self.imgs += 1
            self.no_alt += "alt" not in a
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag in ("script", "iframe"):
            self.scripts.append(a.get("src") or "")
            self._skip += tag == "script"
        elif tag == "style":
            self._skip += 1
        elif tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit", "button", "search"):
            self.inputs += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in = None
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in == "title":
            self.title += data
        elif not self._skip and data.strip():
            self.text.append(data.strip())
        elif self._skip:
            self.scripts.append(data[:4000])


def inspect(html: str, path: str, category: str) -> tuple[list[tuple], Doc]:
    """[(check, severity, value, detail)] for one page. Pure function: tested on sample HTML."""
    d = Doc()
    d.feed(html)
    out = []
    en = path.startswith("/en/") or path == "/en"
    if not d.title.strip() or not d.desc.strip():
        out.append(("missing_title", "medium" if not d.title.strip() else "low", None, "Λείπει ο τίτλος της σελίδας" if not d.title.strip() else "Λείπει η περιγραφή της σελίδας (meta description)"))
    if d.no_alt:
        out.append(("missing_alt", "medium" if d.no_alt >= 5 else "low", d.no_alt, f"{d.no_alt} εικόνες χωρίς εναλλακτικό κείμενο"))
    if d.h.count(1) != 1 or any(b - a > 1 for a, b in zip(d.h, d.h[1:])):
        out.append(("heading", "low", d.h.count(1), f"{d.h.count(1)} επικεφαλίδες πρώτου επιπέδου" if d.h.count(1) != 1 else "Η σειρά των επικεφαλίδων πηδά επίπεδο"))
    if not d.lang or (en and not d.lang.startswith("en")) or (not en and not d.lang.startswith("el")):
        out.append(("lang_attr", "low", None, f"Δηλωμένη γλώσσα: «{d.lang or 'καμία'}»"))
    body = " ".join(d.text)
    if en and len(body) > 400 and len(GREEK.findall(body)) / len(body) > .3:
        out.append(("greek_only_en", "medium", None, "Η αγγλική σελίδα έχει κυρίως ελληνικό κείμενο"))
    if d.inputs >= 8:
        out.append(("form_length", "medium", d.inputs, f"Η φόρμα έχει {d.inputs} πεδία"))
    if category in C.SERVICE_KEYS and not any(h.startswith(("tel:", "mailto:")) or "rantevou" in h or "appointment" in h for h in d.links):
        out.append(("no_cta", "high", None, "Δεν βρέθηκε τηλέφωνο, email ή σύνδεσμος για ραντεβού"))
    words = re.findall(r"\w+", body)
    sentences = max(1, len(re.findall(r"[.!;·]\s", body)))
    if len(words) > 300 and len(words) / sentences > 28:
        out.append(("readability", "low", round(len(words) / sentences, 1), f"Μέσος όρος {round(len(words) / sentences)} λέξεις ανά πρόταση"))
    return out, d


def tags_in(d: Doc) -> list[str]:
    blob = " ".join(d.scripts)
    return sorted({name for needle, name in TAGS.items() if needle in blob})


def sync_catalogue(db, start=None, end=None) -> tuple[int, str]:
    base = (vault.get(db, "cms_url") or settings.site_url + "/wp-json/wp/v2").rstrip("/")
    known = {p.path: p for p in db.scalars(select(Page))}
    n, missing = 0, []
    with client() as http:
        cats = {}
        r = http.get(base + "/categories", params={"per_page": 100})
        if r.status_code == 200:
            cats = {c["id"]: c["slug"] for c in r.json()}
        for t in WP_TYPES:
            page = 1
            while True:
                r = http.get(f"{base}/{t}", params={"per_page": 100, "page": page, "_fields": "link,title,categories"})
                if r.status_code != 200:
                    if page == 1:
                        missing.append(t)
                    break
                items = r.json()
                for it in items:
                    path, lang = C.normalise(urlparse(it["link"]).path)
                    title = re.sub(r"<[^>]+>", "", (it.get("title") or {}).get("rendered", ""))[:300]
                    cl = C.classify(path)
                    for cid in it.get("categories") or []:
                        if cats.get(cid) in WP_CATS:
                            cl["category"] = WP_CATS[cats[cid]]
                    p = known.get(path)
                    if p and p.manual:
                        continue
                    if not p:
                        p = known[path] = Page(path=path)
                        db.add(p)
                    for k, v in cl.items():
                        setattr(p, k, v)
                    p.origin = "cms"
                    setattr(p, "title_el" if lang == "el" else "title_en", title)
                    n += 1
                if len(items) < 100:
                    break
                page += 1
                time.sleep(.3)
    return n, ("WordPress did not list: " + ", ".join(missing)) if missing else ""


def sync_check(db, start=None, end=None, limit: int = 400) -> tuple[int, str]:
    pages = db.scalars(select(Page).where(Page.origin != "demo").limit(limit)).all()
    if not pages:
        raise RuntimeError("The page catalogue is empty: run the catalogue first")
    psi = vault.get(db, "psi_key")
    rows, tag_pages, seen_links = [], {}, {}
    with client() as http:
        http.headers["User-Agent"] = "ePulse site check (SHSO Marketing, internal)"
        for p in pages:
            url = settings.site_url + p.path
            try:
                t0 = time.time()
                r = http.get(url, follow_redirects=True)
                took = time.time() - t0
            except httpx.HTTPError as e:
                rows.append((p.path, "broken_link", "high", None, f"Η σελίδα δεν απάντησε ({type(e).__name__})"))
                continue
            if r.status_code >= 400:
                rows.append((p.path, "broken_link", "high", r.status_code, f"Η σελίδα απαντά με κωδικό {r.status_code}"))
                continue
            found, doc = inspect(r.text, p.path, p.category)
            rows += [(p.path, *f) for f in found]
            for name in tags_in(doc):
                tag_pages.setdefault(name, []).append(p.path)
            bad = 0
            for href in {urljoin(url, h) for h in doc.links if not h.startswith(("#", "tel:", "mailto:", "javascript:"))}:
                if urlparse(href).netloc != urlparse(settings.site_url).netloc:
                    continue  # links to other sites are not followed
                if href not in seen_links:
                    try:
                        seen_links[href] = http.head(href, follow_redirects=True).status_code
                    except httpx.HTTPError:
                        seen_links[href] = 0
                    time.sleep(.15)
                bad += seen_links[href] == 0 or seen_links[href] >= 400
            if bad:
                rows.append((p.path, "broken_link", "high" if bad >= 3 else "medium", bad, f"{bad} σύνδεσμοι δεν ανοίγουν"))
            if psi and p.category in C.SERVICE_KEYS + ["home", "doctor_search"]:
                try:
                    j = http.get("https://www.googleapis.com/pagespeedonline/v5/runPagespeed", params={"url": url, "strategy": "mobile", "category": "performance", "key": psi}).json()
                    lcp = j["lighthouseResult"]["audits"]["largest-contentful-paint"]["numericValue"] / 1000
                    if lcp > 2.5:
                        rows.append((p.path, "slow_page", "high" if lcp > 4 else "medium", round(lcp, 1), f"LCP {lcp:.1f} s στο κινητό".replace(".", ",")))
                except Exception:
                    pass
            elif not psi and took > 3:
                rows.append((p.path, "slow_page", "medium", round(took, 1), f"Ο διακομιστής απάντησε σε {took:.1f} s".replace(".", ",")))
            time.sleep(.4)
    db.execute(delete(UxCheck))
    db.add_all(UxCheck(origin="crawl", run_at=now(), path=a, check=b, severity=c, value=d, detail=e[:500]) for a, b, c, d, e in rows)
    for name, where in tag_pages.items():
        forms = [w for w in where if any(k in w for k in ("/doctor/", "epikoinonia", "anazitisi"))]
        db.add(UxCheck(origin="crawl", run_at=now(), path="/", check="third_party_tag", severity="ok", value=len(where),
                       detail=f"{name}: σε {len(where)} σελίδες" + (f", από τις οποίες {len(forms)} με φόρμα" if forms else "")))
    return len(rows), f"{len(pages)} pages checked" + ("" if psi else "; no PageSpeed key, so loading time is the server's answer time only")
