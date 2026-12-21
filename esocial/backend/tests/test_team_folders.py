"""Team folders in the library (owner, 21/12/2026): groups inside Logos, folders the administrator adds,
subfolders anyone who uploads can add."""
import io

from PIL import Image

from .conftest import ADMIN, EDITOR, VIEWER


def _png():
    b = io.BytesIO()
    Image.new("RGB", (40, 40), "#1a5fb4").save(b, "PNG")
    return b.getvalue()


def test_team_folders(login):
    admin, ed, viewer = login(ADMIN), login(EDITOR), login(VIEWER)
    # only the administrator adds a team folder at the top or a group inside Logos
    assert ed.post("/api/folders", json={"name": "Ιατροί", "shared": True}).status_code == 403
    top = admin.post("/api/folders", json={"name": "Ιατροί δοκιμή", "name_en": "Doctors test", "shared": True}).json()
    assert top["name_en"] == "Doctors test"
    assert admin.put(f"/api/folders/{top['id']}", json={"name": "Ιατροί δοκιμή"}).json()["name_en"] == "Doctors test"   # left out: kept
    assert admin.put(f"/api/folders/{top['id']}", json={"name": "Ιατροί δοκιμή", "name_en": "Doctors"}).json()["name_en"] == "Doctors"
    grp = admin.post("/api/folders", json={"name": "Σημαίες δοκιμή", "shared": True, "shelf": "logo"}).json()
    assert top["shared"] and grp["shelf"] == "logo"
    assert admin.post("/api/folders", json={"name": "ιατροί  δοκιμή", "shared": True}).status_code == 409
    # whoever uploads adds a subfolder; a read-only user does not
    sub = ed.post("/api/folders", json={"name": "Καρδιολογία", "parent_id": top["id"]})
    assert sub.status_code == 201 and sub.json()["shared"] and sub.json()["can_edit"]
    sub = sub.json()
    assert viewer.post("/api/folders", json={"name": "Χ", "parent_id": top["id"]}).status_code == 403
    # everyone sees the team folders; the editor cannot rename the administrator's folder
    seen = {f["id"]: f for f in viewer.get("/api/folders").json()}
    assert top["id"] in seen and sub["id"] in seen and not seen[top["id"]]["can_edit"]
    assert ed.put(f"/api/folders/{top['id']}", json={"name": "Άλλο"}).status_code == 403
    # a file in the subfolder shows when the folder above is open, and counts there
    a = ed.post("/api/assets", files={"file": ("d.png", io.BytesIO(_png()), "image/png")}, data={"name_el": "Φωτογραφία δοκιμής φακέλου", "alt_el": "Δοκιμή"})
    assert a.status_code in (200, 201), a.text
    a = a.json()
    assert viewer.put(f"/api/folders/{sub['id']}/assets/{a['id']}").status_code == 403
    assert ed.put(f"/api/folders/{sub['id']}/assets/{a['id']}").status_code == 204
    assert [x["id"] for x in viewer.get(f"/api/assets?folder={top['id']}").json()] == [a["id"]]
    assert {f["id"]: f["count"] for f in ed.get("/api/folders").json()}[top["id"]] == 1
    assert sub["id"] in next(x for x in ed.get("/api/assets").json() if x["id"] == a["id"])["folders"]
    # a user's own folder is still theirs alone
    own = ed.post("/api/folders", json={"name": "Δικός μου δοκιμή"}).json()
    assert not own["shared"] and own["id"] not in {f["id"] for f in viewer.get("/api/folders").json()}
    assert viewer.put(f"/api/folders/{own['id']}", json={"name": "Χ"}).status_code == 404
    # deleting the folder keeps the file
    assert ed.delete(f"/api/folders/{own['id']}").status_code == 204
    assert admin.delete(f"/api/folders/{top['id']}").status_code == 204
    assert admin.delete(f"/api/folders/{grp['id']}").status_code == 204
    assert sub["id"] not in {f["id"] for f in ed.get("/api/folders").json()}
    assert any(x["id"] == a["id"] for x in ed.get("/api/assets").json())
    assert admin.delete(f"/api/assets/{a['id']}").status_code == 204
