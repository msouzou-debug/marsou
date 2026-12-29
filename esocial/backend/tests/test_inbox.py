"""Inbox (public comments) and listening (mentions, news)."""
from datetime import timedelta
import httpx
import pytest
from sqlalchemy import select

from app import inbox, runtime
from app.config import settings
from app.db import now
from app.models import Account, AuditLog, EmailOutbox, InboxItem
from .conftest import ADMIN, EDITOR, EDITOR2, INBOX, LCA, VIEWER

RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>x</title>
<item><title>Ο ΟΚΥπΥ ανακοίνωσε νέο ωράριο</title><link>https://news.example.cy/a1</link><guid>a1</guid>
<description>&lt;p&gt;Τα Εξωτερικά Ιατρεία αλλάζουν ώρες.&lt;/p&gt;</description><pubDate>Tue, 15 Dec 2026 08:30:00 +0200</pubDate></item>
<item><title>Άσχετη είδηση για τον καιρό</title><link>https://news.example.cy/a2</link><guid>a2</guid><description>Βροχές</description></item>
<item><title>Δηλώσεις για τα νοσοκομεία</title><link>https://news.example.cy/a3</link><guid>a3</guid>
<description>Ο Οργανισμός Κρατικών Υπηρεσιών Υγείας απάντησε.</description></item>
</channel></rss>""".encode()


def test_who_sees_what(login):
    from app import rules

    ed, vw = login(EDITOR), login(VIEWER)
    assert not rules.grant("inbox.view", [("admin", None)]) and not rules.grant("inbox.reply", [("admin", None)])  # an administrator alone does not read the inbox
    r = ed.get("/api/inbox").json()
    assert {i["kind"] for i in r["items"]} == {"comment"} and len(r["items"]) >= 4 and r["can_add"]
    assert vw.get("/api/inbox").status_code == 403
    lst = vw.get("/api/inbox?view=listen").json()  # listening is open to whoever sees statistics
    assert {i["kind"] for i in lst["items"]} == {"mention", "news"} and not lst["can_add"]
    assert not any(i["can"]["act"] for i in lst["items"])
    one = lst["items"][0]["id"]
    assert vw.put(f"/api/inbox/{one}", json={"status": "closed"}).status_code == 403
    comment = r["items"][0]["id"]
    assert vw.put(f"/api/inbox/{comment}", json={"status": "closed"}).status_code == 404  # a comment does not exist for someone who cannot open the inbox
    assert login(LCA).get("/api/inbox").json()["items"] == []  # a hospital contributor sees only the hospital's own
    c = ed.get("/api/inbox/count").json()
    assert c["inbox"] >= 4 and c["listen"] >= 2 and vw.get("/api/inbox/count").json()["inbox"] == 0


def test_handle_a_comment(login, db):
    ed, agent = login(EDITOR), login(INBOX)
    items = ed.get("/api/inbox").json()["items"]
    it = next(i for i in items if "εμβολιασμό" in i["text"])
    agents = ed.get("/api/inbox/agents").json()
    me = next(a for a in agents if a["name"].startswith("Λειτουργός"))
    r = ed.put(f"/api/inbox/{it['id']}", json={"assignee_id": me["id"], "category": "question"}).json()
    assert r["status"] == "progress" and r["assignee"]["id"] == me["id"] and r["category"] == "question"
    assert ed.put(f"/api/inbox/{it['id']}", json={"category": "nonsense"}).status_code == 422
    assert agent.get("/api/inbox?mine=1").json()["items"][0]["id"] == it["id"]
    r = agent.put(f"/api/inbox/{it['id']}", json={"status": "answered", "note": "Απαντήθηκε στο Facebook."}).json()
    assert r["status"] == "answered" and r["answered_by"] and r["notes"][-1]["text"] == "Απαντήθηκε στο Facebook."
    assert it["id"] not in [i["id"] for i in ed.get("/api/inbox").json()["items"]]  # the default list shows open items
    assert it["id"] in [i["id"] for i in ed.get("/api/inbox?status=answered").json()["items"]]
    assert db.scalar(select(AuditLog).where(AuditLog.action == "inbox.update", AuditLog.entity_id == str(it["id"])))
    assert ed.get("/api/inbox?q=ΤΑΕΠ").json()["items"][0]["text"].startswith("Περίμενα")


def test_refer_and_suggest(login, db):
    ed = login(EDITOR)
    it = next(i for i in ed.get("/api/inbox").json()["items"] if "ΤΑΕΠ" in i["text"])
    assert ed.post(f"/api/inbox/{it['id']}/refer", json={"note": ""}).status_code == 422
    r = ed.post(f"/api/inbox/{it['id']}/refer", json={"note": "Παράπονο για αναμονή στο ΤΑΕΠ."}).json()
    assert r["status"] == "referred" and r["mailed"] is False  # no address set: recorded only
    old = settings.patient_rights_email
    settings.patient_rights_email = "rights@example.org"
    try:
        r = ed.post(f"/api/inbox/{it['id']}/refer", json={"note": "Δεύτερη αποστολή με διεύθυνση."}).json()
    finally:
        settings.patient_rights_email = old
    assert r["mailed"] is True
    mail = db.scalars(select(EmailOutbox).where(EmailOutbox.to == "rights@example.org")).all()[-1]
    assert f"/#/inbox/{it['id']}" in mail.body and it["url"] in mail.body
    assert "Περίμενα" not in mail.body and it["author"] not in mail.body  # the comment and its author stay out of the e-mail
    s = ed.post(f"/api/inbox/{it['id']}/suggest").json()
    assert s["stub"] and "Γραφείο Δικαιωμάτων Ασθενών" in s["text"]
    assert ed.get("/api/inbox").json()["items"]  # suggesting changed nothing
    assert db.get(InboxItem, it["id"]).status == "referred"
    news = next(i for i in ed.get("/api/inbox?view=listen").json()["items"] if i["kind"] == "news")
    assert ed.post(f"/api/inbox/{news['id']}/suggest").status_code == 422


def test_add_by_hand(login, db):
    ed = login(EDITOR2)
    li = db.scalar(select(Account).where(Account.network == "li"))
    bad = {"kind": "comment", "account_id": li.id, "url": "http://insecure.example/x", "text": "Σχόλιο"}
    assert ed.post("/api/inbox", json=bad).status_code == 422
    assert ed.post("/api/inbox", json={"kind": "comment", "url": "https://www.linkedin.com/x", "text": "Χωρίς λογαριασμό"}).status_code == 422
    r = ed.post("/api/inbox", json={**bad, "url": "https://www.linkedin.com/feed/update/1", "author": "Δείγμα", "text": "Υπάρχουν θέσεις για νοσηλευτές;"})
    assert r.status_code == 201 and r.json()["network"] == "li" and r.json()["source"] == "manual" and r.json()["status"] == "new"
    assert login(VIEWER).post("/api/inbox", json=bad).status_code == 403


def test_keywords_and_feed(db, monkeypatch):
    monkeypatch.setattr(inbox, "MAX_SEARCHES", 0)   # this test is about the configured feeds only
    monkeypatch.setattr(settings, "listen_read_pages", False)
    kws = inbox.keywords()
    assert inbox.matches("Νέα από τον οκυπυ σήμερα", kws) and inbox.matches("Statement by SHSO.", kws)
    assert not inbox.matches("A day at the fishsoup festival", kws)  # no match inside another word
    entries = inbox.parse_feed(RSS)
    assert len(entries) == 3 and entries[0]["text"] == "Τα Εξωτερικά Ιατρεία αλλάζουν ώρες." and entries[0]["at"].year == 2026
    for evil in (b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss/>', b"x" * (inbox.MAX_FEED + 1)):
        try:
            inbox.parse_feed(evil)
            assert False
        except ValueError:
            pass

    class R:
        content = RSS

        def raise_for_status(self):
            pass

    calls = []
    monkeypatch.setattr(inbox.httpx, "get", lambda url, **kw: calls.append(url) or R())
    monkeypatch.setattr(settings, "listen_feeds", "https://news.example.cy/rss https://down.example.cy/rss")
    first = inbox.collect(db, meta=False)
    assert first["feeds"] == {"added": 2, "errors": [], "abroad": 0, "other": 0} and len(calls) == 2  # the weather item does not match; the second feed repeats the first
    assert inbox.collect(db, meta=False)["feeds"]["added"] == 0  # nothing is stored twice
    monkeypatch.setattr(inbox.httpx, "get", lambda url, **kw: (_ for _ in ()).throw(httpx.ConnectError("down")))
    assert inbox.collect(db, meta=False)["feeds"]["errors"] == ["news.example.cy: ConnectError", "down.example.cy: ConnectError"]
    assert inbox.last_run(db)["feeds"]["added"] == 0
    db.commit()
    runtime.refresh(db, force=True)  # the run record in app_settings does not disturb the settings


def test_meta_collection_shape(db, monkeypatch):
    """Meta itself is not reachable from the build: this only checks how an answer of the expected shape is stored."""
    def fake(path, token, **params):
        if path == "/me/accounts":
            return True, {"data": [{"id": "P1", "name": "ΟΚΥπΥ", "access_token": "page", "instagram_business_account": {"id": "I1", "username": "okypy.cy"}}]}
        if path == "/P1/posts":
            return True, {"data": [{"id": "P1_9", "permalink_url": "https://www.facebook.com/p/9", "comments": {"data": [
                {"id": "c1", "message": "Πού κλείνω ραντεβού;", "from": {"id": "U1", "name": "Δείγμα"}, "created_time": "2026-12-16T09:00:00+0000", "permalink_url": "https://www.facebook.com/p/9?c=1"},
                {"id": "c2", "message": "Η απάντησή μας", "from": {"id": "P1", "name": "ΟΚΥπΥ"}, "created_time": "2026-12-16T09:05:00+0000"}]}}]}
        if path == "/P1/tagged":
            return False, "HTTP 400. (#10) permission"
        if path == "/I1/media":
            return True, {"data": [{"id": "m1", "permalink": "https://www.instagram.com/p/m1", "comments": {"data": [{"id": "ic1", "text": "Μπράβο", "username": "someone", "timestamp": "2026-12-16T10:00:00+0000"}]}}]}
        return True, {"data": [{"id": "t1", "caption": "Με τον @okypy.cy", "username": "partner", "timestamp": "2026-12-16T11:00:00+0000", "permalink": "https://www.instagram.com/p/t1"}]}

    monkeypatch.setattr(inbox.netstats, "_get", fake)
    monkeypatch.setattr(settings, "meta_token", "k")
    assert inbox.collect(db, feeds=False)["meta"] is None  # switched off: Meta is not asked
    monkeypatch.setattr(settings, "meta_collect", True)
    res = inbox.collect(db, feeds=False)["meta"]
    assert res["added"] == 3 and res["errors"] == ["Facebook tags: HTTP 400. (#10) permission"]  # our own reply is left out
    c = db.scalar(select(InboxItem).where(InboxItem.external_id == "fbc:c1"))
    assert c.kind == "comment" and c.network == "fb" and c.account_id and c.received_at.hour == 9 and c.url.endswith("?c=1")
    assert db.scalar(select(InboxItem).where(InboxItem.external_id == "igt:t1")).kind == "mention"
    assert inbox.collect(db, feeds=False)["meta"]["added"] == 0
    db.commit()


def test_retention(db):
    from datetime import timedelta

    old = now() - timedelta(days=30 * settings.inbox_keep_months + 5)
    a = inbox.add(db, kind="comment", source="sample", external_id="old:1", text="παλιό, απαντημένο", received_at=old)
    b = inbox.add(db, kind="comment", source="sample", external_id="old:2", text="παλιό, ανοιχτό", received_at=old)
    a.status = "answered"
    db.flush()
    assert inbox.purge(db) == 1
    db.commit()
    assert db.get(InboxItem, b.id) and not db.scalar(select(InboxItem).where(InboxItem.external_id == "old:1"))


def test_tone_and_trends(login, db, monkeypatch):
    from app import ai

    ed = login(EDITOR)
    assert inbox.rate(db) == 0  # no assistant: nothing is rated and nothing is guessed
    sent = []

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"content": [{"text": "1: negative\n2. Positive\n3: neutral\nrest unclear"}]}

    monkeypatch.setattr(settings, "gateway_url", "https://assistant.example")
    monkeypatch.setattr(ai.httpx, "post", lambda url, **kw: sent.append(kw["json"]) or R())
    total = len(db.scalars(select(InboxItem)).all())
    assert inbox.rate(db, batch=5) == 3
    db.commit()
    prompt = sent[0]["messages"][0]["content"]
    assert "1. " in prompt and "Δείγμα χρήστη" not in prompt and "deigma_xristi" not in prompt  # the author never goes out
    rated = db.scalars(select(InboxItem).where(InboxItem.tone_by == "ai")).all()
    assert sorted(r.tone for r in rated) == ["neg", "neu", "pos"]
    assert len(db.scalars(select(InboxItem).where(InboxItem.tone_by == "tried")).all()) == 2  # asked once, not asked again
    monkeypatch.setattr(settings, "tone_auto", False)
    assert inbox.rate(db) == 0 and len(sent) == 1  # switched off: nothing is sent
    monkeypatch.setattr(settings, "tone_auto", True)
    while inbox.rate(db, batch=50):
        pass
    db.commit()
    assert not db.scalars(select(InboxItem).where(InboxItem.tone == "", InboxItem.tone_by == "")).all() and total
    it = ed.get("/api/inbox?status=all").json()["items"][0]
    r = ed.put(f"/api/inbox/{it['id']}", json={"tone": "neg"}).json()
    assert r["tone"] == "neg" and r["tone_by"] == "user"
    assert ed.put(f"/api/inbox/{it['id']}", json={"tone": "angry"}).status_code == 422
    assert it["id"] in [i["id"] for i in ed.get("/api/inbox?status=all&tone=neg").json()["items"]]
    assert it["id"] not in [i["id"] for i in ed.get("/api/inbox?status=all&tone=pos").json()["items"]]
    t = ed.get("/api/inbox/trends?weeks=8").json()
    assert len(t["weeks"]) == 8 and all(len(v) == 8 for v in t["tone"].values()) and t["total"] >= 4
    assert sum(sum(v) for v in t["tone"].values()) == t["total"] == sum(sum(v) for v in t["source"].values()) == sum(t["category"].values())
    assert t["tone"]["neg"][-1] + t["tone"]["neg"][-2] >= 1 and t["response"]["answered"] >= 1 and t["response"]["median_all"] is not None
    assert set(ed.get("/api/inbox/trends?view=listen").json()["source"]) <= {"news", "fb", "ig", "other"}
    assert login(VIEWER).get("/api/inbox/trends").status_code == 403 and login(VIEWER).get("/api/inbox/trends?view=listen").status_code == 200


def test_listening_date_filter(login, db):
    """Owner, 21/12/2026: the listening list takes a from/to date. Days are Cyprus days, both ends included."""
    from datetime import datetime, timedelta
    from app.common import TZ
    from app.models import InboxItem
    ed = login(EDITOR)
    day = datetime(2026, 3, 10, 23, 30, tzinfo=TZ)   # 23:30 in Cyprus: the 10th there, whatever the server clock says
    rows = [InboxItem(kind="news", source="manual", external_id=f"datetest-{i}", author="Δοκιμή", text=f"ΟΚΥπΥ δοκιμή ημερομηνίας {i}", url="", status="new", received_at=day + timedelta(days=i)) for i in range(3)]
    db.add_all(rows); db.commit()
    ids = lambda qs: {i["id"] for i in ed.get("/api/inbox?view=listen&status=all&q=δοκιμή ημερομηνίας" + qs).json()["items"]}  # noqa: E731
    assert ids("") == {r.id for r in rows}
    assert ids("&since=2026-03-11&until=2026-03-11") == {rows[1].id}
    assert ids("&since=2026-03-11") == {rows[1].id, rows[2].id}
    assert ids("&until=2026-03-10") == {rows[0].id}
    assert ed.get("/api/inbox?view=listen&since=nonsense").status_code == 422
    for r in rows:
        db.delete(r)
    db.commit()


def test_search_feed_keeps_articles_that_name_us_only_in_the_text(db, monkeypatch):
    """A Google News search has matched on the whole article; its entries carry the headline only, so the keywords are not asked again."""
    from app.models import InboxItem
    feed = ('<rss><channel><item><title>Σεβασμός προς τους γονείς ZZ</title><link>https://news.example/zz-1</link><guid>zz-1</guid><source url="https://www.philenews.com">Philenews</source>'
            '<pubDate>Mon, 28 Dec 2026 06:00:00 GMT</pubDate></item></channel></rss>').encode()

    class R:
        content, status_code = feed, 200

        def raise_for_status(self):
            pass
    monkeypatch.setattr(inbox.httpx, "get", lambda *a, **k: R())
    try:
        monkeypatch.setattr(inbox, "MAX_SEARCHES", 0)
        monkeypatch.setattr(inbox.settings, "spokesperson_name", "")
        monkeypatch.setattr(inbox.settings, "listen_feeds", "https://www.example.com/rss")
        assert inbox.collect_feeds(db)["added"] == 0        # an ordinary feed: the headline has to carry a keyword
        monkeypatch.setattr(inbox.settings, "listen_feeds", "https://news.google.com/rss/search?q=%22%CE%9F%CE%9A%CE%A5%CF%80%CE%A5%22&hl=el")
        assert inbox.collect_feeds(db)["added"] == 1 and inbox.collect_feeds(db)["added"] == 0   # kept once
    finally:
        for i in db.query(InboxItem).filter(InboxItem.url == "https://news.example/zz-1"):
            db.delete(i)
        db.commit()


def test_every_keyword_is_searched_in_the_news(monkeypatch):
    """A hospital named in the keywords gets its own news search, so an article that names only the hospital is found."""
    assert "Μακάρειο Νοσοκομείο" in settings.listen_keywords and "Γενικού Νοσοκομείου Λευκωσίας" in settings.listen_keywords
    monkeypatch.setattr(inbox.settings, "listen_feeds", "https://www.example.com/rss")
    monkeypatch.setattr(inbox.settings, "listen_keywords", "ΟΚΥπΥ, Μακάρειο Νοσοκομείο, ab, ΟΚΥπΥ")
    monkeypatch.setattr(inbox.settings, "spokesperson_name", "")
    feeds = inbox.feed_list()
    assert feeds[0] == "https://www.example.com/rss" and len(feeds) == 2 and feeds[1].startswith("https://news.google.com/rss/search?q=%22")
    assert inbox.searches() == ['"ΟΚΥπΥ" OR "Μακάρειο Νοσοκομείο"']   # names share one search
    monkeypatch.setattr(inbox.settings, "listen_keywords", ", ".join(f"λέξη{n}" for n in range(120)))
    assert len(inbox.feed_list()) == 1 + -(-inbox.MAX_SEARCHES // inbox.GROUP)


def test_subject_keywords_and_defaults():
    """A subject written with the Organisation's name is searched as name + subject; a plain name as an exact phrase."""
    assert inbox.search_query("Μακάρειο Νοσοκομείο") == '"Μακάρειο Νοσοκομείο"' and inbox.search_query("ΟΚΥπΥ") == '"ΟΚΥπΥ"'
    assert inbox.search_query("Παράπονα ΟΚΥπΥ") == '"ΟΚΥπΥ" Παράπονα' and inbox.search_query("Αποζημίωση από ΟΑΥ ΟΚΥπΥ") == '"ΟΚΥπΥ" Αποζημίωση από ΟΑΥ'
    kw = [k.strip() for k in settings.listen_keywords.split(",")]
    for must in ("Κέντρα Υγείας ΟΚΥπΥ", "Διεύθυνση Ψυχικής Υγείας ΟΚΥπΥ", "Παράπονα ασθενών ΟΚΥπΥ", "Ασθενοφόρα ΟΚΥπΥ", "Προϋπολογισμός ΟΚΥπΥ", "Νοσηλευτές ΟΚΥπΥ", "Καθαριότητα ΟΚΥπΥ"):
        assert must in kw
    qs = inbox.searches()
    assert len(kw) == len(set(kw)) <= inbox.MAX_SEARCHES and len(qs) <= 23   # far fewer requests than keywords
    for w in kw:   # and still every default keyword is asked for
        core = [p for p in w.split() if inbox.fold(p) not in inbox.ORG] or [w]
        assert any(all(p in q for p in core) for q in qs), w
    assert '"ΟΚΥπΥ" (Ασθενοφόρα OR Διεύθυνση OR Παράπονα' in " | ".join(qs) and '"ΟΚΥπΥ" Διοικητικό Συμβούλιο' in qs
    assert "Παράπονα" in inbox.topics() and len(inbox.topics()) <= 40


def test_word_lists_and_link_check(login, db, monkeypatch):
    """The spokesperson keeps the keywords as a list; a pasted article is read and checked against them."""
    c = login(ADMIN)
    w = c.get("/api/inbox/words").json()
    assert w["can_edit"] and "ΟΚΥπΥ" in w["keywords"] and w["max_keywords"] == inbox.MAX_SEARCHES
    r = c.put("/api/inbox/words", json={"keywords": ["ΟΚΥπΥ", "οκυπυ", "Μακάρειο  Νοσοκομείο", "Παιδιατρική Μακαρείου"], "topics": ["Παράπονα"]})
    assert r.status_code == 200 and r.json()["keywords"] == ["ΟΚΥπΥ", "Μακάρειο Νοσοκομείο", "Παιδιατρική Μακαρείου"] and r.json()["topics"] == ["Παράπονα"]
    assert c.put("/api/inbox/words", json={"keywords": ["α,β γ"], "topics": []}).status_code == 422
    assert c.put("/api/inbox/words", json={"keywords": [], "topics": []}).status_code == 422
    assert login(VIEWER).put("/api/inbox/words", json={"keywords": ["ΟΚΥπΥ"], "topics": []}).status_code == 403

    page = "<html><head><title>Σεβασμός</title><script>var x='ΟΚΥπΥ'</script></head><body><p>Οι γονείς περίμεναν ώρες στην Παιδιατρική Μακαρείου χωρίς ενημέρωση.</p></body></html>"
    monkeypatch.setattr(inbox, "read_page", lambda url: inbox.page_text(page.encode()))
    monkeypatch.setattr(inbox, "check_url", lambda url: "news.example.com")
    r = c.post("/api/inbox/link", json={"url": "https://news.example.com/a/1"}).json()
    assert r["found"] == ["Παιδιατρική Μακαρείου"] and r["title"] == "Σεβασμός" and not r["saved"] and "Οι γονείς" in r["extract"]
    r = c.post("/api/inbox/link", json={"url": "https://news.example.com/a/1", "save": True}).json()
    assert r["saved"]
    assert c.post("/api/inbox/link", json={"url": "https://news.example.com/a/1", "save": True}).json()["known"] == r["saved"]
    assert c.put("/api/admin/settings", json={"reset": ["listen_keywords", "listen_topics"]}).status_code == 200
    assert "Κέντρα Υγείας ΟΚΥπΥ" in c.get("/api/inbox/words").json()["keywords"]


def test_only_public_addresses_are_read():
    for bad in ("http://example.com/a", "https://localhost/a", "https://10.227.56.22/a", "https://dapsite/a", "https://intranet.local/a", "https://127.0.0.1:443/x"):
        with pytest.raises(ValueError):
            inbox.check_url(bad)


def test_feed_with_headline_only_is_read_in_full(db, monkeypatch):
    """A publisher's own feed names the hospital only inside the article: the page is read once and the article is kept."""
    feed = b"""<rss><channel><item><guid>p1</guid><title>Respect for the parents</title><link>https://news.example.com/p1</link></item>
    <item><guid>p2</guid><title>Football results</title><link>https://news.example.com/p2</link></item></channel></rss>"""
    monkeypatch.setattr(inbox, "feed_list", lambda: ["https://news.example.com/feed"])
    monkeypatch.setattr(inbox.httpx, "get", lambda *a, **k: type("R", (), {"content": feed, "raise_for_status": lambda self: None})())
    read = []
    monkeypatch.setattr(inbox, "read_page", lambda url: (read.append(url), ("t", "Στο Μακάρειο Νοσοκομείο οι γονείς περίμεναν." if url.endswith("p1") else "Γκολ."))[1])
    inbox._seen.clear()
    assert inbox.collect_feeds(db)["added"] == 1 and len(read) == 2
    assert inbox.collect_feeds(db)["added"] == 0 and len(read) == 2   # each page is read once


def test_refused_search_is_asked_again_and_named(db, monkeypatch):
    """The search service refuses a request made too fast: it is asked once more, and a failure says which search and why."""
    calls = []

    class R:
        content = b"<rss><channel></channel></rss>"

        def __init__(self, code):
            self.status_code = code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("x", request=None, response=self)
    monkeypatch.setattr(inbox.time, "sleep", lambda s: None)
    monkeypatch.setattr(inbox, "feed_list", lambda: ["https://news.google.com/rss/search?q=%22SHSO%22&hl=el"])
    monkeypatch.setattr(inbox.httpx, "get", lambda *a, **k: (calls.append(1), R(429 if len(calls) == 1 else 200))[1])
    assert inbox.collect_feeds(db) == {"added": 0, "errors": [], "abroad": 0, "other": 0} and len(calls) == 2
    monkeypatch.setattr(inbox.httpx, "get", lambda *a, **k: R(429))
    assert inbox.collect_feeds(db)["errors"] == ['news.google.com ["SHSO"]: HTTP 429']


def test_only_news_about_cyprus_is_kept(db, monkeypatch):
    """A Greek outlet's article on «Κέντρα Υγείας» is dropped; a Cypriot outlet's is kept, and so is any that names a place in Cyprus."""
    from app.config import settings
    assert inbox.cypriot("Νέες ώρες στα Κέντρα Υγείας", "www.philenews.com") and inbox.cypriot("x", "news.rik.cy")
    assert not inbox.cypriot("Νέες ώρες στα Κέντρα Υγείας της Αττικής", "www.iefimerida.gr")
    assert inbox.cypriot("Ελλείψεις στο Γενικό Νοσοκομείο Λάρνακας", "www.iefimerida.gr") and inbox.cypriot("Τι απαντά ο ΟΚΥπΥ", "")
    assert not inbox.specific("Κέντρα Υγείας") and inbox.specific("Κέντρα Υγείας ΟΚΥπΥ") and inbox.specific("Μακάρειο Νοσοκομείο")
    assert all(inbox.specific(w.strip()) for w in type(settings)().listen_keywords.split(","))   # every default keyword is tied to Cyprus
    assert inbox.needle("Διοικητικό Συμβούλιο ΟΚΥπΥ") == inbox.fold("Διοικητικό Συμβούλιο") and inbox.needle("ΟΚΥπΥ") == "οκυπυ"
    monkeypatch.setattr(settings, "listen_keywords", "ΟΚΥπΥ, Κέντρα Υγείας")
    monkeypatch.setattr(settings, "spokesperson_name", "")
    qs = inbox.searches()
    monkeypatch.setattr(settings, "listen_keywords", "Κέντρα Υγείας")
    assert qs == ['"ΟΚΥπΥ"', '("Κέντρα Υγείας") ' + inbox.PLACE]
    feed = ('<rss><channel>'
            '<item><guid>cy1</guid><title>Νέες ώρες στα Κέντρα Υγείας - Philenews</title><link>https://news.google.com/a1</link><source url="https://www.philenews.com">Philenews</source></item>'
            '<item><guid>gr1</guid><title>Νέες ώρες στα Κέντρα Υγείας της Αττικής - iefimerida</title><link>https://news.google.com/a2</link><source url="https://www.iefimerida.gr">iefimerida</source></item>'
            '<item><guid>gr2</guid><title>Κύπρος: τι αλλάζει στα Κέντρα Υγείας - Greek outlet</title><link>https://news.google.com/a3</link><source url="https://www.example.gr">x</source></item>'
            '</channel></rss>').encode()

    class R:
        status_code, content = 200, feed
        def raise_for_status(self): pass
    monkeypatch.setattr(settings, "listen_feeds", "")
    monkeypatch.setattr(inbox, "PAUSE", 0)
    monkeypatch.setattr(inbox.httpx, "get", lambda *a, **k: R())
    res = inbox.collect_feeds(db)
    assert res["added"] == 2 and res["abroad"] == 1   # the Greek outlet's article on Attica is not kept
    monkeypatch.setattr(settings, "listen_cyprus_only", False)
    assert inbox.collect_feeds(db)["added"] == 1 and inbox.searches() == ['"Κέντρα Υγείας"']
    db.rollback()


def test_latin_abbreviations_are_checked_too(monkeypatch):
    """«SHSO» is also an abbreviation abroad: it is asked with a place in Cyprus and its results go through the Cyprus check."""
    from app.config import settings
    monkeypatch.setattr(settings, "listen_keywords", "ΟΚΥπΥ, OKYPY, SHSO, Μακάρειο Νοσοκομείο")
    monkeypatch.setattr(settings, "spokesperson_name", "")
    assert inbox.searches() == ['"ΟΚΥπΥ" OR "Μακάρειο Νοσοκομείο"', '("OKYPY" OR "SHSO") ' + inbox.PLACE]
    assert not inbox.cypriot("SHS báo lãi quý 4 tăng mạnh", "vnexpress.net") and inbox.cypriot("SHSO announces new clinic", "cyprus-mail.com")


def test_a_search_that_names_us_is_still_checked(db, monkeypatch):
    """The search service answered «"ΟΚΥπΥ" Κέντρα Υγείας» with a Vietnamese site's article in Greek. No search is taken at its word."""
    from app.config import settings
    feed = ('<rss><channel><item><guid>vn1</guid><title>Αν οι τοπικοί ηγέτες δεν ενδιαφέρονται για την υγεία, πώς θα αναπτυχθούν τα κέντρα υγείας; - Vietnam.vn</title>'
            '<link>https://news.google.com/vn1</link><source url="https://www.vietnam.vn">Vietnam.vn</source></item></channel></rss>').encode()

    class R:
        status_code, content = 200, feed
        def raise_for_status(self): pass
    monkeypatch.setattr(settings, "listen_keywords", "Κέντρα Υγείας ΟΚΥπΥ")
    monkeypatch.setattr(settings, "spokesperson_name", "")
    monkeypatch.setattr(settings, "listen_feeds", "")
    monkeypatch.setattr(inbox.httpx, "get", lambda *a, **k: R())
    assert inbox.searches() == ['"ΟΚΥπΥ" Κέντρα Υγείας'] and inbox.collect_feeds(db) == {"added": 0, "errors": [], "abroad": 1, "other": 0}


def test_same_article_is_kept_once_and_doubles_are_tidied(db):
    """One article reached us by two searches under two ids and links, and each copy got its own tone."""
    from app.models import InboxItem
    head = "ΟΚΥπΥ: Επαναρχίζουν εμφυτεύσεις μόνιμων βηματοδοτών και ICD στο ΓΝ Πάφου"
    a = inbox.add(db, kind="news", source="rss", external_id="dup-1", text=head + " - SigmaLive", url="https://news.google.com/rss/articles/AAA", author="news.google.com")
    assert a and inbox.add(db, kind="news", source="rss", external_id="dup-2", text=head + " - Sigmalive. " + head, url="https://news.google.com/rss/articles/BBB", author="news.google.com") is None
    assert inbox.add(db, kind="news", source="manual", external_id="dup-3", text=head + " | SigmaLive. …κείμενο του άρθρου", url="https://www.sigmalive.com/news/1", author="sigmalive.com") is None
    assert inbox.add(db, kind="news", source="rss", external_id="dup-4", text="ΟΚΥπΥ: Νέος αξονικός τομογράφος στο ΓΝ Πάφου από τον Ιανουάριο - SigmaLive", author="news.google.com")
    b = InboxItem(kind="news", source="rss", external_id="dup-5", text=head + " - Sigmalive", url="https://www.sigmalive.com/news/1", author="sigmalive.com", tone="pos", tone_by="ai", notes=[])
    a.tone, a.tone_by = "neu", "ai"
    db.add(b)
    db.flush()
    assert inbox.tidy(db) == 1   # stored before the check: the copy with the publisher's link stays, the other is closed with its tone
    assert (b.status, b.tone) == ("new", "pos") and (a.status, a.tone) == ("closed", "pos") and "Διπλή εγγραφή" in a.notes[-1]["text"]
    assert inbox.tidy(db) == 0
    db.rollback()


def test_tv_and_radio_mentions_are_logged_by_hand(login, db):
    """eSocial cannot listen to a broadcast: the Press Office logs what was heard, and it counts like any other mention."""
    from app import boardnote
    from app.common import today
    c = login(ADMIN)
    at = (inbox.now() - timedelta(hours=2)).isoformat()
    body = {"medium": "tv", "channel": "ΡΙΚ1", "programme": "Ειδήσεις 20:00", "heard_at": at, "text": "Ρεπορτάζ για τις αναμονές στο ΤΑΕΠ του Γενικού Νοσοκομείου Λευκωσίας.", "tone": "neg"}
    it = c.post("/api/inbox/broadcast", json=body).json()
    assert (it["kind"], it["source"], it["author"], it["tone"], it["tone_by"]) == ("news", "tv", "ΡΙΚ1 · Ειδήσεις 20:00", "neg", "user")
    assert c.post("/api/inbox/broadcast", json={**body, "medium": "radio", "channel": "Ράδιο Πρώτο", "programme": ""}).status_code == 201   # the same words on another medium are another mention
    assert c.post("/api/inbox/broadcast", json={**body, "heard_at": (inbox.now() + timedelta(days=2)).isoformat()}).status_code == 422
    assert c.post("/api/inbox/broadcast", json={**body, "medium": "web"}).status_code == 422
    assert c.get("/api/inbox/channels").json()["channels"][:2] == ["Ράδιο Πρώτο", "ΡΙΚ1"]
    assert it["id"] in [r["id"] for r in c.get("/api/inbox?view=listen&status=all").json()["items"]]
    assert login(VIEWER).post("/api/inbox/broadcast", json=body).status_code == 403
    row = db.get(InboxItem, it["id"])
    made = boardnote._item(4, "x", "y", [row])
    assert made["outlet"] == "ΡΙΚ1 · Ειδήσεις 20:00" and {row.id, row.id + 1} & {r.id for r in boardnote.candidates(db, today() - timedelta(days=7), today())}   # one of the two: same words
    assert inbox.cypriot("Αναμονές στα επείγοντα", "www.ant1live.com") 
    settings.listen_tv_sites = True
    try:
        assert any("site:ant1live.com" in f.replace("%3A", ":") for f in inbox.feed_list())
    finally:
        settings.listen_tv_sites = False


def test_loose_search_results_must_be_about_health(db, monkeypatch):
    """Asked for the Organisation on the TV channels' sites, the search returned Sigmalive's article on a US bill on microchips."""
    feed = ('<rss><channel><item><guid>tr1</guid><title>Ο Τραμπ δεν θα υπογράψει νομοσχέδιο για τις εξαγωγές μικροτσίπ - SigmaLive</title><link>https://news.google.com/tr1</link>'
            '<source url="https://www.sigmalive.com">SigmaLive</source></item><item><guid>tr2</guid><title>Νέος αξονικός τομογράφος στην Πάφο από τον Φεβρουάριο - SigmaLive</title>'
            '<link>https://news.google.com/tr2</link><source url="https://www.sigmalive.com">SigmaLive</source></item></channel></rss>').encode()

    class R:
        status_code, content = 200, feed
        def raise_for_status(self): pass
    monkeypatch.setattr(settings, "listen_keywords", "Κέντρα Υγείας ΟΚΥπΥ")
    monkeypatch.setattr(settings, "spokesperson_name", "")
    monkeypatch.setattr(settings, "listen_feeds", "")
    monkeypatch.setattr(inbox.httpx, "get", lambda *a, **k: R())
    assert inbox.collect_feeds(db) == {"added": 1, "errors": [], "abroad": 0, "other": 1}
    db.rollback()


def test_cypriot_outlet_news_from_abroad_is_left_out():
    """A Cypriot outlet also carries Greek and world news."""
    assert inbox.foreign("Ελλάδα: Υποχρεωτική χρήση μάσκας σε νοσοκομεία λόγω έξαρσης Covid και γρίπης - SigmaLive")
    assert inbox.foreign("Νέα μέτρα στα νοσοκομεία", "https://www.sigmalive.com/news/greece/1343580/x") and inbox.foreign("ΗΠΑ: Ελλείψεις φαρμάκων στα νοσοκομεία")
    assert not inbox.foreign("Υποχρεωτική χρήση μάσκας στα νοσοκομεία του ΟΚΥπΥ, όπως και στην Ελλάδα") and not inbox.foreign("Ασθενής από την Πάφο μεταφέρθηκε στην Αθήνα")
    assert not inbox.foreign("Επαναρχίζουν οι εμφυτεύσεις βηματοδοτών", "https://www.sigmalive.com/news/dimosia-igeia/1/x") and not inbox.foreign("Ελλείψεις νοσηλευτών στα ΤΑΕΠ")
