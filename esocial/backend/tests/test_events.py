"""Events: the register, the checklist, the guest list, the invitation draft and what came of the event."""
import email
import io
import struct
import zipfile
from datetime import datetime, timedelta, timezone

from app import mailfile
from app.models import Asset, Event, Folder, FolderItem, InboxItem, Post, Statement
from app.routers import events as ev

from .conftest import ADMIN, APPROVER, EDITOR, INBOX, VIEWER
from .test_cards_desk import SPOKES

WHEN = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=3)
BASE = {"title": "Τελετή Εγκαινίων Νευρολογικής Κλινικής", "kind": "inaug", "starts_at": WHEN.isoformat(), "ends_at": (WHEN + timedelta(hours=1)).isoformat(),
        "place": "ΓΝ Λευκωσίας", "speaker": "Εκπρόσωπος Τύπου", "keywords": "νευρολογικής κλινικής, stroke unit"}


def _wipe(db):
    for m in (Post, Statement):
        for r in db.query(m).filter(m.event_id.isnot(None)):
            db.delete(r)
    db.query(InboxItem).filter(InboxItem.source == "test-ev").delete()
    db.query(Event).delete()
    db.commit()


def test_who_reaches_events(login):
    for who in (VIEWER, INBOX):
        assert login(who).get("/api/events").status_code == 403
    for who in (ADMIN, EDITOR, SPOKES):
        assert login(who).get("/api/events").status_code == 200


def test_register_checklist_and_guests(login, db):
    c = login(SPOKES)
    assert c.post("/api/events", json={**BASE, "title": "x"}).status_code == 422
    assert c.post("/api/events", json={**BASE, "ends_at": (WHEN - timedelta(hours=1)).isoformat()}).status_code == 422
    e = c.post("/api/events", json=BASE).json()
    try:
        labels = [i["el"] for i in e["checklist"]]
        assert "Αποστολή προσκλήσεων" in labels and "Δίσκος, ψαλίδια, κορδέλα" in labels and e["checklist"][0]["g"] == "inv" and e["todo"] == len(labels) and e["done"] == 0
        assert [x["id"] for x in c.get("/api/events").json()] == [e["id"]] and c.get("/api/events?when=past").json() == []
        day = WHEN.astimezone(ev.TZ).date().isoformat()
        assert len(c.get(f"/api/events?start={day}&end={day}").json()) == 1

        # a tick is stamped by the server; an item the team adds keeps its one wording
        cl = [{**i, "done": i["el"] == "Αποστολή προσκλήσεων"} for i in e["checklist"]] + [{"text": "Στάθμευση επισήμων", "done": False}]
        e = login(EDITOR).put(f"/api/events/{e['id']}", json={"checklist": cl}).json()
        ticked = next(i for i in e["checklist"] if i["done"])
        assert e["done"] == 1 and ticked["by"] and ticked["at"] and e["checklist"][-1]["text"] == "Στάθμευση επισήμων" and e["title"] == BASE["title"]
        again = c.put(f"/api/events/{e['id']}", json={"checklist": e["checklist"]}).json()
        assert next(i for i in again["checklist"] if i["done"])["by"] == ticked["by"]   # the first tick stays on record

        guests = [{"name": "Άννα Δοκιμαστή", "org": "Υπουργείο Υγείας", "email": "a.dokimasti@moh.example", "status": "yes"},
                  {"name": "=Βασίλης Τεστ", "org": "", "email": "v.test@media.example", "status": "invited"},
                  {"name": "Γιώργος Χωρίς", "org": "", "email": "", "status": "invited"},
                  {"name": "Δέσποινα Όχι", "org": "", "email": "d.ochi@media.example", "status": "no"}]
        assert c.put(f"/api/events/{e['id']}", json={"attendees": [{"name": "x", "email": "not an address"}]}).status_code == 422
        e = c.put(f"/api/events/{e['id']}", json={"attendees": guests}).json()
        assert e["guests"] == 4 and e["coming"] == 1

        # guests of earlier events are offered when the next guest list is made
        e2 = c.post("/api/events", json={**BASE, "title": "Δεύτερη εκδήλωση", "attendees": guests[:1]}).json()
        ppl = c.get("/api/events/people").json()
        assert ppl[0]["email"] == "a.dokimasti@moh.example" and ppl[0]["events"] == 2 and ppl[0]["org"] == "Υπουργείο Υγείας" and len(ppl) == 4
        assert login(VIEWER).get("/api/events/people").status_code == 403
        assert c.delete(f"/api/events/{e2['id']}").status_code == 204

        # the invitation is a draft for Outlook: unsent, guests in Bcc, nobody who declined
        r = c.get(f"/api/events/{e['id']}/invitation")
        m = email.message_from_bytes(r.content, policy=email.policy.default)
        assert r.status_code == 200 and m["X-Unsent"] == "1" and "a.dokimasti@moh.example" in m["Bcc"] and "d.ochi" not in m["Bcc"] and not m["To"]
        assert BASE["title"] in m["Subject"] and "ΓΝ Λευκωσίας" in m.get_body(preferencelist=("plain",)).get_content() and WHEN.astimezone(ev.TZ).strftime("%d/%m/%Y") in m.get_body(preferencelist=("plain",)).get_content()
        assert "Venue: " in email.message_from_bytes(c.get(f"/api/events/{e['id']}/invitation?lang=en").content, policy=email.policy.default).get_body(preferencelist=("plain",)).get_content()

        # guests added after a draft get a draft of their own; the server keeps who already had one
        now_ = c.get(f"/api/events/{e['id']}").json()["attendees"]
        assert [bool(a.get("mailed")) for a in now_] == [True, True, False, False]
        assert c.get(f"/api/events/{e['id']}/invitation?only=new").status_code == 409
        more = [{k: v for k, v in a.items() if k != "mailed"} for a in now_] + [{"name": "Ελένη Νέα", "org": "", "email": "e.nea@media.example", "status": "invited"}]
        assert [bool(a.get("mailed")) for a in c.put(f"/api/events/{e['id']}", json={"attendees": more}).json()["attendees"]] == [True, True, False, False, False]
        bcc = email.message_from_bytes(c.get(f"/api/events/{e['id']}/invitation?only=new").content, policy=email.policy.default)["Bcc"]
        assert bcc.strip() == "e.nea@media.example"
        assert c.get(f"/api/events/{e['id']}/invitation?only=new").status_code == 409

        csv = c.get(f"/api/events/{e['id']}/guests.csv").content.decode("utf-8-sig")
        assert "Ονοματεπώνυμο;Φορέας" in csv and "'=Βασίλης Τεστ" in csv and "Θα έρθει" in csv

        log = login(ADMIN).get("/api/admin/audit")
        assert log.status_code == 200 and "event.update" in log.text and "Δοκιμαστή" not in log.text and "moh.example" not in log.text   # guests stay out of the activity log
    finally:
        _wipe(db)
    assert c.get("/api/events").json() == []


def test_no_addresses_no_draft(login, db):
    c = login(SPOKES)
    e = c.post("/api/events", json=BASE).json()
    try:
        assert c.get(f"/api/events/{e['id']}/invitation").status_code == 409
    finally:
        _wipe(db)


def test_coverage_posts_statements_and_mentions(login, db):
    c, ed = login(SPOKES), login(EDITOR)
    past = {**BASE, "starts_at": (WHEN - timedelta(days=5)).isoformat(), "ends_at": None}
    e = c.post("/api/events", json=past).json()
    try:
        assert c.get("/api/events?when=past").json()[0]["id"] == e["id"]
        p = ed.post("/api/posts", json={"text_el": "Εγκαίνια της νέας κλινικής", "event_id": e["id"]}).json()
        assert p["event_id"] == e["id"] and ed.post("/api/posts", json={"text_el": "x", "event_id": 999999}).status_code == 422
        said = (WHEN - timedelta(days=5)).astimezone(ev.TZ).date().isoformat()
        s = c.post("/api/statements", json={"said_on": said, "topic": "Εγκαίνια", "text": "Η νέα κλινική θα εξυπηρετεί όλη την Κύπρο."}).json()
        db.add_all([InboxItem(kind="news", source="test-ev", external_id="ev1", text="Εγκαίνια Νευρολογικής Κλινικής και Stroke Unit στο ΓΝ Λευκωσίας", tone="pos", received_at=WHEN - timedelta(days=4)),
                    InboxItem(kind="news", source="test-ev", external_id="ev2", text="Άσχετη είδηση για τα ΤΑΕΠ", tone="neg", received_at=WHEN - timedelta(days=4)),
                    InboxItem(kind="news", source="test-ev", external_id="ev3", text="Stroke unit: παλιά είδηση", tone="neu", received_at=WHEN - timedelta(days=40))])
        db.commit()
        cov = c.get(f"/api/events/{e['id']}/coverage").json()
        assert [x["id"] for x in cov["posts"]] == [p["id"]] and cov["statements"] == [] and s["id"] in [x["id"] for x in cov["near"]]
        assert cov["mentions"]["n"] == 1 and cov["mentions"]["pos"] == 1 and cov["has_keywords"]
        assert c.put(f"/api/events/{e['id']}/statements/{s['id']}").status_code == 200
        cov = c.get(f"/api/events/{e['id']}/coverage").json()
        assert [x["id"] for x in cov["statements"]] == [s["id"]] and s["id"] not in [x["id"] for x in cov["near"]]
        assert c.get("/api/events?when=past").json()[0]["posts"] == 1

        # removing the event keeps the post and the statement
        assert c.delete(f"/api/events/{e['id']}").status_code == 204
        assert ed.get(f"/api/posts/{p['id']}").json()["event_id"] is None
        db.expire_all()
        assert db.get(Statement, s["id"]).event_id is None
        db.delete(db.get(Statement, s["id"]))
        db.delete(db.get(Post, p["id"]))
        db.commit()
    finally:
        _wipe(db)


def test_today_box_shows_coming_events(login, db):
    c = login(SPOKES)
    e = c.post("/api/events", json=BASE).json()
    try:
        assert [x["id"] for x in c.get("/api/spokes/summary").json()["today"]["events"]] == [e["id"]]
        assert "events" not in login(VIEWER).get("/api/spokes/summary").json()["today"]
    finally:
        _wipe(db)


# --- a small compound file, enough to stand in for an invitation saved from Outlook -------------------------------

def _cfb(root: dict) -> bytes:
    """root: {stream name: bytes, storage name: {stream name: bytes}}. Every stream goes to the mini stream; 512-byte sectors."""
    END, FREE = 0xFFFFFFFE, 0xFFFFFFFF
    ents, mini = [], b""

    def entry(name, kind, start=END, size=0):
        raw = name.encode("utf-16-le") + b"\x00\x00"
        return {"raw": raw, "kind": kind, "left": FREE, "right": FREE, "child": FREE, "start": start, "size": size}

    def add(tree: dict) -> int:
        """Adds the children as a right-leaning chain; the reader walks left and right alike. Returns the first child."""
        first = prev = None
        for name, val in tree.items():
            nonlocal mini
            if isinstance(val, dict):
                e = entry(name, 1)
                ents.append(e)
                idx = len(ents) - 1
                e["child"] = add(val)
            else:
                e = entry(name, 2, len(mini) // 64, len(val))
                mini += val + b"\x00" * (-len(val) % 64)
                ents.append(e)
                idx = len(ents) - 1
            if prev is None:
                first = idx
            else:
                ents[prev]["right"] = idx
            prev = idx
        return first if first is not None else FREE

    ents.append(entry("Root Entry", 5))
    ents[0]["child"] = add(root)
    n_dir = -(-len(ents) * 128 // 512)
    n_mini = -(-len(mini) // 512)
    n_minifat = -(-(len(mini) // 64) * 4 // 512)
    # sector layout: 0 = FAT, then directory, mini FAT, mini stream
    dir0, mf0, ms0 = 1, 1 + n_dir, 1 + n_dir + n_minifat
    total = ms0 + n_mini
    assert total <= 127
    fat = [0xFFFFFFFD] + [FREE] * 127
    for a, n in ((dir0, n_dir), (mf0, n_minifat), (ms0, n_mini)):
        for i in range(n):
            fat[a + i] = a + i + 1 if i < n - 1 else END
    minifat = []
    for e in ents:
        if e["kind"] == 2:
            k = -(-e["size"] // 64) or 1
            minifat += [e["start"] + i + 1 for i in range(k - 1)] + [END]
    ents[0]["start"], ents[0]["size"] = ms0, len(mini)
    head = bytearray(512)
    head[:8] = mailfile.CFB
    struct.pack_into("<HHHHH", head, 0x18, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<I", head, 0x2C, 1)
    struct.pack_into("<I", head, 0x30, dir0)
    struct.pack_into("<I", head, 0x38, 4096)
    struct.pack_into("<II", head, 0x3C, mf0, n_minifat)
    struct.pack_into("<II", head, 0x44, END, 0)
    struct.pack_into("<109I", head, 0x4C, 0, *([FREE] * 108))
    d = b""
    for e in ents:
        b = bytearray(128)
        b[:len(e["raw"])] = e["raw"]
        struct.pack_into("<H", b, 0x40, len(e["raw"]))
        b[0x42] = e["kind"]
        struct.pack_into("<III", b, 0x44, e["left"], e["right"], e["child"])
        struct.pack_into("<I", b, 0x74, e["start"])
        struct.pack_into("<Q", b, 0x78, e["size"])
        d += bytes(b)
    pad = lambda x: x + b"\x00" * (-len(x) % 512)  # noqa: E731
    return bytes(head) + struct.pack("<128I", *fat) + pad(d) + pad(struct.pack("<%dI" % len(minifat), *minifat)) + pad(mini)


def _invitation() -> bytes:
    u = lambda s: s.encode("utf-16-le")  # noqa: E731
    ft = lambda dt: int((dt - datetime(1601, 1, 1, tzinfo=timezone.utc)).total_seconds()) * 10_000_000  # noqa: E731
    start, end = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc), datetime(2026, 12, 11, 9, 30, tzinfo=timezone.utc)
    # named properties of the appointment set: place is 0x8002, start 0x8003, end 0x8004 in this file
    names = b"".join(struct.pack("<IHH", lid, 3 << 1, idx) for lid, idx in ((0x8208, 2), (0x820D, 3), (0x820E, 4)))
    props = b"\x00" * 32 + b"".join(struct.pack("<HHIQ", 0x0040, pid, 6, ft(t)) for pid, t in ((0x8003, start), (0x8004, end)))
    return _cfb({"__substg1.0_0037001F": u("FW: Τελετή Εγκαινίων Νευρολογικής Κλινικής"), "__substg1.0_001A001F": u("IPM.Schedule.Meeting.Request"),
                 "__substg1.0_0C1A001F": u("Γραφείο Επικοινωνίας"), "__substg1.0_1000001F": u("Σας περιμένουμε.\r\n\r\nΤο περιεχόμενο αυτής της επιστολής είναι εμπιστευτικό."),
                 "__substg1.0_8002001F": u("Νευρολογική Κλινική ΓΝ Λευκωσίας (4ος όροφος)"), "__properties_version1.0": props,
                 "__nameid_version1.0": {"__substg1.0_00020102": ev.mailfile.APPOINTMENT, "__substg1.0_00030102": names},
                 "__recip_version1.0_#00000000": {"__substg1.0_3001001F": u("Άννα Δοκιμαστή (Υπουργείο Υγείας)"), "__substg1.0_39FE001F": u("a.dokimasti@shso.example")},
                 "__recip_version1.0_#00000001": {"__substg1.0_3001001F": u("Βασίλης Τεστ"), "__substg1.0_3003001F": u("/o=ExchangeLabs/ou=x/cn=vtest")}})


def test_invitation_from_outlook(login):
    c = login(SPOKES)
    r = c.post("/api/events/mail", files={"file": ("x.msg", io.BytesIO(_invitation()), "application/octet-stream")})
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["title"] == "Τελετή Εγκαινίων Νευρολογικής Κλινικής" and m["kind"] == "inaug" and m["is_meeting"]
    assert m["place"].startswith("Νευρολογική Κλινική") and m["starts_at"].startswith("2026-12-11T08:00") and m["ends_at"].startswith("2026-12-11T09:30")
    assert m["notes"] == "Σας περιμένουμε." and m["organiser"] == "Γραφείο Επικοινωνίας"
    assert m["attendees"] == [{"name": "Άννα Δοκιμαστή", "org": "Υπουργείο Υγείας", "email": "a.dokimasti@shso.example", "status": "invited"}, {"name": "Βασίλης Τεστ", "org": "", "email": "", "status": "invited"}]
    assert c.post("/api/events/mail", files={"file": ("x.msg", io.BytesIO(b"not a mail"), "application/octet-stream")}).status_code == 422
    assert login(VIEWER).post("/api/events/mail", files={"file": ("x.msg", io.BytesIO(_invitation()), "application/octet-stream")}).status_code == 403


PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8cfc000000301010018dd8db00000000049454e44ae426082")


def test_event_material_goes_to_its_library_folder(login, db):
    c = login(SPOKES)   # the spokesperson cannot upload to the library, but can file an event's material
    e = c.post("/api/events", json=BASE).json()
    try:
        attach = lambda n, name, data, extra={}: {f"__attach_version1.0_#0000000{n}": {"__substg1.0_3707001F": name.encode("utf-16-le"), "__substg1.0_37010102": data,  # noqa: E731
                                                                                       "__properties_version1.0": b"\x00" * 8 + struct.pack("<HHIQ", 0x0003, 0x3705, 6, 1), **extra}}
        msg = _cfb({"__substg1.0_0037001F": "Πρόσκληση".encode("utf-16-le"), **attach(0, "Αφίσα.png", PNG), **attach(1, "Πρόγραμμα.pdf", b"%PDF-1.4 test"),
                    **attach(2, "logo.png", PNG, {"__substg1.0_3712001F": "image001@x".encode("utf-16-le")}), **attach(3, "clip.mp4", b"0000")})
        r = c.post(f"/api/events/{e['id']}/files", files={"file": ("x.msg", io.BytesIO(msg), "application/octet-stream")})
        assert r.status_code == 200 and r.json()["added"] == 2 and r.json()["skipped"] == 1, r.text   # the signature picture is not an attachment; video goes through the library
        fid = r.json()["folder_id"]
        db.expire_all()
        f = db.get(Folder, fid)
        top = db.get(Folder, f.parent_id)
        assert f.shared and BASE["title"] in f.name and top.name == "Εκδηλώσεις" and top.name_en == "Events" and top.parent_id is None
        rows = login(EDITOR).get(f"/api/assets?folder={fid}").json()
        assert sorted(a["filename"] for a in rows) == ["Αφίσα.png", "Πρόγραμμα.pdf"] and {a["kind"] for a in rows} == {"image", "pdf"}
        assert c.get(f"/api/events/{e['id']}").json()["files"] == 2
        # the same invitation again adds nothing; a plain file is filed as it is
        assert c.post(f"/api/events/{e['id']}/files", files={"file": ("x.msg", io.BytesIO(msg), "application/octet-stream")}).json()["added"] == 0
        assert c.post(f"/api/events/{e['id']}/files", files={"file": ("Φωτογραφία.png", io.BytesIO(PNG), "image/png")}).json() == {"added": 1, "skipped": 0, "folder_id": fid}
        assert login(VIEWER).post(f"/api/events/{e['id']}/files", files={"file": ("a.png", io.BytesIO(PNG), "image/png")}).status_code == 403
        # a file already in the library is put in the event's folder without a copy; the library lists the event folders by date
        aid = rows[0]["id"]
        e2 = c.post("/api/events", json={**BASE, "starts_at": "2031-05-20T09:00:00Z", "ends_at": None}).json()
        r = c.post(f"/api/events/{e2['id']}/library", json={"asset_ids": [aid, aid]})
        assert r.status_code == 200 and r.json()["added"] == 1, r.text
        assert c.post(f"/api/events/{e2['id']}/library", json={"asset_ids": [aid]}).json()["added"] == 0
        assert c.post(f"/api/events/{e2['id']}/library", json={"asset_ids": [10 ** 9]}).status_code == 404
        assert login(VIEWER).post(f"/api/events/{e2['id']}/library", json={"asset_ids": [aid]}).status_code == 403
        fl = login(VIEWER).get("/api/events/folders").json()
        mine = [x for x in fl["events"] if x["event_id"] in (e["id"], e2["id"])]
        assert fl["top"] == top.id and [x["event_id"] for x in mine] == [e2["id"], e["id"]] and mine[0]["day"] == "2031-05-20" and mine[0]["files"] == 1 and mine[1]["thumb"]
        # the material goes with the invitation draft, unless the user leaves it out
        c.put(f"/api/events/{e['id']}", json={"attendees": [{"name": "Α", "email": "a@x.example"}]})
        info = c.get(f"/api/events/{e['id']}").json()["mail"]
        assert info["files"] == 3 and info["left_out"] == 0 and info["size"] > 0
        m = email.message_from_bytes(c.get(f"/api/events/{e['id']}/invitation").content, policy=email.policy.default)
        names = sorted(p.get_filename() for p in m.iter_attachments())
        assert names == ["ekdilosi.ics", "Αφίσα.png", "Πρόγραμμα.pdf", "Φωτογραφία.png"] and "Ημερομηνία" in m.get_body(preferencelist=("plain",)).get_content()
        assert next(p for p in m.iter_attachments() if p.get_filename() == "Αφίσα.png").get_content() == PNG
        assert [p.get_filename() for p in email.message_from_bytes(c.get(f"/api/events/{e['id']}/invitation?attach=false").content, policy=email.policy.default).iter_attachments()] == ["ekdilosi.ics"]
        # the event lists its material; taking a file out leaves it in the library; a file deleted from the library stops counting
        m = c.get(f"/api/events/{e2['id']}").json()
        assert m["files"] == 1 and [a["id"] for a in m["material"]] == [aid]
        assert login(VIEWER).delete(f"/api/events/{e2['id']}/library/{aid}").status_code == 403
        assert c.delete(f"/api/events/{e2['id']}/library/{aid}").status_code == 204 and c.get(f"/api/events/{e2['id']}").json()["files"] == 0
        assert c.delete(f"/api/events/{e2['id']}/library/{aid}").status_code == 404
        assert any(a["id"] == aid for a in login(EDITOR).get("/api/assets").json())
        before = c.get(f"/api/events/{e['id']}").json()["files"]
        assert login(APPROVER).delete(f"/api/assets/{rows[1]['id']}").status_code in (200, 204)
        assert c.get(f"/api/events/{e['id']}").json()["files"] == before - 1
        assert c.delete(f"/api/events/{e2['id']}").status_code == 204
        assert c.delete(f"/api/events/{e['id']}").status_code == 204   # the files stay in the library
        assert len(login(EDITOR).get(f"/api/assets?folder={fid}").json()) == 2
    finally:
        db.expire_all()
        for a in db.query(Asset).filter(Asset.tags.isnot(None)).all():
            if "εκδήλωση" in (a.tags or []):
                db.query(FolderItem).filter(FolderItem.asset_id == a.id).delete()
                db.delete(a)
        for f in db.query(Folder).filter(Folder.shared.is_(True), Folder.name.like("%" + BASE["title"] + "%")).all():
            db.delete(f)
        db.flush()
        for f in db.query(Folder).filter(Folder.shared.is_(True), Folder.name == "Εκδηλώσεις", Folder.parent_id.is_(None)).all():
            db.delete(f)
        db.commit()
        _wipe(db)


def _word(rows) -> bytes:
    """A Word document with one table, enough to stand in for the team's checklist."""
    cell = lambda t: f"<w:tc><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:tc>"  # noqa: E731
    xml = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:tbl>'
           + "".join("<w:tr>" + "".join(cell(c) for c in r) + "</w:tr>" for r in rows) + "</w:tbl></w:body></w:document>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def test_checklist_with_responsible_people_and_calendar_file(login, db):
    c = login(SPOKES)
    e = c.post("/api/events", json=BASE).json()
    try:
        doc = _word([["ΔΡΑΣΕΙΣ", "ΟΡΓ/ΥΠΗΡΕΣΙΑ", "ΥΠΕΥΘΥΝΟ ΑΤΟΜΟ", ""], ["Προσκλήσεις", "", "", ""], ["Αποστολή προσκλήσεων", "ΟΚΥπΥ", "Άννα Δοκιμαστή", ""],
                      ["", "", "", ""], ["Εξοπλισμός", "", "", ""], ["Αγιασμός", "ΓΝ Δοκιμής", "Βασίλης Τεστ", ""]])
        up = lambda who, data: who.post(f"/api/events/{e['id']}/checklist/file", files={"file": ("λίστα.docx", io.BytesIO(data), "application/octet-stream")})  # noqa: E731
        assert login(VIEWER).post(f"/api/events/{e['id']}/checklist/file", files={"file": ("a.docx", io.BytesIO(doc), "application/octet-stream")}).status_code == 403
        assert up(c, b"not a document").status_code == 422 and up(c, _word([["ΔΡΑΣΕΙΣ", "", ""]])).status_code == 422
        assert up(c, doc).json() == {"rows": 2}
        cl = c.get(f"/api/events/{e['id']}").json()["checklist"]
        assert [(i["group"], i["text"], i["org"], i["owner"]) for i in cl] == [("Προσκλήσεις", "Αποστολή προσκλήσεων", "ΟΚΥπΥ", "Άννα Δοκιμαστή"), ("Εξοπλισμός", "Αγιασμός", "ΓΝ Δοκιμής", "Βασίλης Τεστ")]
        # a tick survives a second import, and the person responsible is saved with an edit
        cl[1]["done"], cl[1]["owner"] = True, "Γιώργος Νέος"
        saved = c.put(f"/api/events/{e['id']}", json={"checklist": cl}).json()["checklist"]
        assert saved[1]["owner"] == "Γιώργος Νέος" and saved[1]["by"]
        assert up(c, doc).json() == {"rows": 2} and c.get(f"/api/events/{e['id']}").json()["checklist"][1]["done"]
        # the next event starts with who was responsible for the same action last time
        c.put(f"/api/events/{e['id']}", json={"checklist": [{"el": "Αγιασμός", "en": "Blessing", "g": "equip", "owner": "Βασίλης Τεστ", "org": "ΓΝ Δοκιμής"}]})
        e2 = c.post("/api/events", json={**BASE, "title": "Δεύτερα εγκαίνια"}).json()
        nxt = {i["el"]: i for i in e2["checklist"]}
        assert nxt["Αγιασμός"]["owner"] == "Βασίλης Τεστ" and nxt["Αγιασμός"]["org"] == "ΓΝ Δοκιμής" and nxt["Catering"]["owner"] == ""
        assert c.delete(f"/api/events/{e2['id']}").status_code == 204
        # the people to pick from: the users of eSocial, then others named with an e-mail; a bad e-mail is refused
        one = {"el": "Αγιασμός", "en": "Blessing", "g": "equip"}
        assert c.put(f"/api/events/{e['id']}", json={"checklist": [{**one, "owner": "Χ", "owner_email": "not-an-email"}]}).status_code == 422
        c.put(f"/api/events/{e['id']}", json={"checklist": [{**one, "owner": "Έλενα Εξωτερική", "owner_email": "elena@hospital.example", "org": "ΓΝ Δοκιμής"}]})
        got = c.get(f"/api/events/{e['id']}").json()
        assert SPOKES in [t["email"] for t in got["team"]] and got["me"]["email"] == SPOKES
        assert got["others"] == [{"name": "Έλενα Εξωτερική", "email": "elena@hospital.example", "org": "ΓΝ Δοκιμής"}]
        e3 = c.post("/api/events", json={**BASE, "title": "Τρίτα εγκαίνια"}).json()
        assert next(i for i in e3["checklist"] if i["el"] == "Αγιασμός")["owner_email"] == "elena@hospital.example"
        assert c.delete(f"/api/events/{e3['id']}").status_code == 204
        # dates due: an overdue open action counts as late; the user's own open actions come across events, overdue first
        past, later = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%d"), (datetime.now(timezone.utc) + timedelta(days=9)).strftime("%Y-%m-%d")
        assert c.put(f"/api/events/{e['id']}", json={"checklist": [{**one, "due": "12/01/2027"}]}).status_code == 422
        rows = [{**one, "owner": "Εκπρόσωπος", "owner_email": SPOKES, "due": later}, {"text": "Σημαίες", "owner": "Εκπρόσωπος", "owner_email": SPOKES.upper(), "due": past},
                {"text": "Έγινε ήδη", "owner": "Εκπρόσωπος", "owner_email": SPOKES, "due": past, "done": True}, {"text": "Catering", "owner": "Έλενα Εξωτερική", "owner_email": "elena@hospital.example", "due": past}]
        assert c.put(f"/api/events/{e['id']}", json={"checklist": rows}).json()["late"] == 2
        acts = [a for a in c.get("/api/events/my-actions").json() if a["event_id"] == e["id"]]
        assert [(a["el"], a["late"]) for a in acts] == [("Σημαίες", True), ("Αγιασμός", False)] and acts[1]["en"] == "Blessing"
        assert login(INBOX).get("/api/events/my-actions").status_code == 403
        # the reminder draft: to that person only, their open actions, nothing sent
        r = c.get(f"/api/events/{e['id']}/reminder?who=ELENA@hospital.example")
        m = email.message_from_bytes(r.content, policy=email.policy.default)
        body = m.get_content()
        assert r.status_code == 200 and m["To"] == "elena@hospital.example" and m["X-Unsent"] == "1" and "Catering" in body and "έχει λήξει" in body and "Σημαίες" not in body
        assert c.get(f"/api/events/{e['id']}/reminder?who=nobody@x.example").status_code == 409 and login(VIEWER).get(f"/api/events/{e['id']}/reminder?who={SPOKES}").status_code == 403
        # the Excel file: one row per action, totals as formulas
        r = c.get(f"/api/events/{e['id']}/checklist.xlsx")
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(r.content)).active
        assert r.status_code == 200 and ws["B11"].value == "Αγιασμός" and ws["D14"].value == "Έλενα Εξωτερική" and ws["G13"].value == "Ναι" and ws["F12"].number_format == "DD/MM/YYYY"
        assert ws["B5"].value == "=COUNTA(B11:B14)" and ws["B6"].value.startswith("=COUNTIF(G11:G14") and ws["B7"].value == "=B5-B6" and "TODAY()" in ws["B8"].value
        # the calendar file: the event's own time, in UTC, and its title
        r = c.get(f"/api/events/{e['id']}/calendar.ics")
        ics = r.content.decode("utf-8").replace("\r\n ", "")
        assert r.status_code == 200 and "BEGIN:VEVENT" in ics and "DTSTART:" + WHEN.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ") in ics and BASE["title"] in ics
        assert all(len(ln.encode("utf-8")) <= 75 for ln in r.content.decode("utf-8").split("\r\n"))
        assert login(VIEWER).get(f"/api/events/{e['id']}/calendar.ics").status_code == 403
        assert c.get(f"/api/events/{e['id']}").json()["staff_domains"] == ["shso.org.cy"]
        log = login(ADMIN).get("/api/admin/audit").text
        assert "event.checklist_import" in log and "Δοκιμαστή" not in log   # names stay out of the activity log
    finally:
        _wipe(db)


def test_kind_is_guessed_from_the_title():
    for title, kind in (("Δημοσιογραφική Διάσκεψη για την ανακαίνιση", "press"), ("Τελετή παράδοσης δωρεάς", "donation"), ("3ο Σεμινάριο Μεταμοσχευτικής", "seminar"),
                        ("Φωταγώγηση ΓΝ Λάρνακας - Παγκόσμια Ημέρα Διαβήτη", "awareness"), ("Συνάντηση", "other")):
        assert ev.guess_kind(title) == kind
