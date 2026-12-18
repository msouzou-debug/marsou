"""Personal folders in the library, the organisation-wide unit, and the brand guidelines."""
import io

from PIL import Image

from app import ai
from app.config import settings
from .conftest import ADMIN, APPROVER, EDITOR, VIEWER


def _up(c, **form):
    b = io.BytesIO()
    Image.new("RGB", (300, 300), (10, 90, 160)).save(b, "JPEG")
    r = c.post("/api/assets", data={"name_el": "Αρχείο", "alt_el": "Περιγραφή", "has_people": "false", **form}, files={"file": ("f.jpg", io.BytesIO(b.getvalue()), "image/jpeg")})
    assert r.status_code == 201, r.text
    return r.json()


def test_folders_are_personal_and_nest(login):
    ed, ap = login(EDITOR), login(APPROVER)
    top = ed.post("/api/folders", json={"name": "  Εκστρατεία   2027 "}).json()
    assert top["name"] == "Εκστρατεία 2027" and top["parent_id"] is None
    sub = ed.post("/api/folders", json={"name": "Φωτογραφίες", "parent_id": top["id"]}).json()
    assert sub["parent_id"] == top["id"]
    assert ed.post("/api/folders", json={"name": "φωτογραφίες", "parent_id": top["id"]}).status_code == 409   # same name, same place
    assert ed.post("/api/folders", json={"name": "Φωτογραφίες"}).status_code == 201                              # fine at another level
    a = _up(ed)
    assert ed.put(f"/api/folders/{sub['id']}/assets/{a['id']}").status_code == 204
    assert ed.put(f"/api/folders/{sub['id']}/assets/{a['id']}").status_code == 204   # twice changes nothing
    assert [f["count"] for f in ed.get("/api/folders").json() if f["id"] == sub["id"]] == [1]
    inside = ed.get(f"/api/assets?folder={sub['id']}").json()
    assert [x["id"] for x in inside] == [a["id"]] and inside[0]["folders"] == [sub["id"]]
    # the file is still in the shared library for a colleague, who sees none of the editor's folders
    assert a["id"] in [x["id"] for x in ap.get("/api/assets").json()]
    assert ap.get("/api/folders").json() == [] or all(f["id"] not in (top["id"], sub["id"]) for f in ap.get("/api/folders").json())
    assert ap.get(f"/api/assets?folder={sub['id']}").json() == []
    assert ap.put(f"/api/folders/{sub['id']}/assets/{a['id']}").status_code == 404
    assert ap.put(f"/api/folders/{sub['id']}", json={"name": "Δικό μου"}).status_code == 404
    assert ap.delete(f"/api/folders/{top['id']}").status_code == 404
    # a colleague files the same file in a folder of their own
    mine = ap.post("/api/folders", json={"name": "Του υπευθύνου"}).json()
    assert ap.put(f"/api/folders/{mine['id']}/assets/{a['id']}").status_code == 204
    # rename, take out, and delete with what is inside; the file stays
    assert ed.put(f"/api/folders/{sub['id']}", json={"name": "Εικόνες"}).json()["name"] == "Εικόνες"
    assert ed.delete(f"/api/folders/{top['id']}").status_code == 204
    assert all(f["id"] not in (top["id"], sub["id"]) for f in ed.get("/api/folders").json())
    assert a["id"] in [x["id"] for x in ed.get("/api/assets").json()]
    assert ap.get(f"/api/assets?folder={mine['id']}").json()[0]["id"] == a["id"]
    assert ap.delete(f"/api/folders/{mine['id']}/assets/{a['id']}").status_code == 204
    assert ap.get(f"/api/assets?folder={mine['id']}").json() == []


def test_folder_depth_limit(login):
    ed, parent = login(EDITOR), None
    for i in range(4):
        r = ed.post("/api/folders", json={"name": f"Επίπεδο {i}", "parent_id": parent})
        assert r.status_code == 201
        parent = r.json()["id"]
    assert ed.post("/api/folders", json={"name": "Πέμπτο", "parent_id": parent}).status_code == 422


def test_general_unit_is_shared(login):
    ed = login(EDITOR)
    units = ed.get("/api/meta").json()["units"]
    assert [u["key"] for u in units[:2]] == ["shso", "central"] and units[0]["name_el"] == "ΟΚΥπΥ (γενικά)"
    a = _up(ed, unit="shso")
    assert a["unit"] == "shso"
    assert a["id"] in [x["id"] for x in login("contributor.lca@shso.org.cy").get("/api/assets").json()]   # every hospital sees it


def test_brand_guidelines(login, monkeypatch):
    ed, ap, vi, ad = login(EDITOR), login(APPROVER), login(VIEWER), login(ADMIN)
    doc = _up(ed, guide="true", name_el="Οδηγός ταυτότητας")
    assert doc["guide"] is True
    assert doc["id"] in [x["id"] for x in ed.get("/api/assets?guide=true").json()]
    b = vi.get("/api/brand").json()
    assert doc["id"] in [d["id"] for d in b["docs"]] and b["can_edit"] is False
    assert ed.put("/api/brand", json={"rules": "x"}).status_code == 403
    assert vi.put("/api/brand", json={"rules": "x"}).status_code == 403
    assert ap.put("/api/brand", json={"rules": "x" * 4001}).status_code == 422
    text = "Γράφουμε «ΟΚΥπΥ», ποτέ «Ο.Κ.Υπ.Υ.». Χωρίς θαυμαστικά."
    assert ap.put("/api/brand", json={"rules": "  " + text + " "}).json()["rules"] == text
    b = ed.get("/api/brand").json()
    assert b["rules"] == text and b["updated_by"] and ad.get("/api/brand").json()["can_edit"] is True
    # the assistant gets the rules for writing and checking, not for tone
    assert text in ai.system("draft", text) and "brand_guidelines" in ai.system("check", text)
    assert ai.system("tone", text) == ai.SYSTEM and ai.system("draft", "") == ai.SYSTEM
    r = ed.post("/api/ai", json={"action": "draft", "text": "αιμοδοσία"})
    assert r.status_code == 200, r.text
    sent = {}

    class R:
        def raise_for_status(self): pass
        def json(self): return {"content": [{"type": "text", "text": "ok"}]}

    def fake(url, **kw):
        sent.update(kw["json"])
        return R()

    monkeypatch.setattr(settings, "gateway_url", "https://gateway.test")
    monkeypatch.setattr(ai.httpx, "post", fake)
    assert ed.post("/api/ai", json={"action": "draft", "text": "αιμοδοσία"}).json()["text"] == "ok"
    assert text in sent["system"]
    assert ap.put("/api/brand", json={"rules": ""}).status_code == 200   # leave the shared test data clean


def test_shared_folders_by_type(login):
    ed = login(EDITOR)
    before = ed.get("/api/assets/shelves").json()
    photo, logo, guide = _up(ed), _up(ed, brand="true"), _up(ed, guide="true", brand="true")
    assert (photo["shelf"], logo["shelf"], guide["shelf"]) == ("photo", "logo", "guide")
    after = ed.get("/api/assets/shelves").json()
    assert after["all"] == before["all"] + 3 and all(after[k] == before[k] + 1 for k in ("photo", "logo", "guide")) and after["video"] == before["video"]
    assert sum(after[k] for k in ("photo", "video", "doc", "card", "design", "logo", "guide")) == after["all"]   # every file sits in exactly one
    # the designer's artwork has its own folder, apart from logos; a file is moved between them from its edit form
    art = _up(ed, design="true")
    assert art["shelf"] == "design" and not art["brand"] and ed.get("/api/assets/shelves").json()["design"] == before["design"] + 1
    moved = ed.put(f"/api/assets/{logo['id']}", json={"brand": False, "design": True}).json()
    assert moved["shelf"] == "design" and ed.put(f"/api/assets/{logo['id']}", json={"brand": True, "design": False}).json()["shelf"] == "logo"
    ids = lambda k: [x["id"] for x in ed.get(f"/api/assets?shelf={k}").json()]
    assert logo["id"] in ids("logo") and logo["id"] not in ids("photo") and guide["id"] in ids("guide") and guide["id"] not in ids("logo")


def test_card_captions_are_not_in_the_template_list(login, db):
    from sqlalchemy import select
    from app.models import PostTemplate

    ed = login(EDITOR)
    if not db.scalar(select(PostTemplate).where(PostTemplate.card == "doctor")):
        db.add(PostTemplate(name_el="Προφίλ γιατρού", text_el="Δρ. [Όνομα και επώνυμο]\n[Ειδικότητα]", card="doctor"))
        db.commit()
    rows = ed.get("/api/templates").json()
    doc = [t for t in rows if t["card"] == "doctor"]
    assert len(doc) == 1 and any(not t["card"] for t in rows)   # the screen leaves out the ones with a card kind
    # editing the caption's text keeps it a card caption
    t = doc[0]
    out = ed.put(f"/api/templates/{t['id']}", json={"name_el": t["name_el"], "text_el": t["text_el"] + "\n#ΟΚΥπΥ"}).json()
    assert out["card"] == "doctor" and out["text_el"].endswith("#ΟΚΥπΥ")
