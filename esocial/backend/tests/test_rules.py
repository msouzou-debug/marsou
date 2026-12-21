from datetime import date

from app import rules
from app.auth import roles_from_groups


def test_matrix_shape():
    assert len(rules.PMAP) == 29
    assert rules.PMAP["post.approve"] == {"admin": "", "approver": "y", "editor": "", "contrib": "", "inbox": "", "viewer": "", "spokes": ""}
    assert rules.PMAP["inbox.view"]["admin"] == "" and rules.PMAP["inbox.view"]["viewer"] == ""  # no patient data for them
    # the spokesperson reads what a read-only user reads, works the spokesperson's desk and writes no posts
    sp = {k for k, v in rules.PMAP.items() if v["spokes"]}
    assert sp == {"post.view", "lib.view", "camp.view", "stats.view", "stats.export", "spokes.view", "spokes.edit", "events.view", "events.edit"}
    assert rules.PMAP["spokes.edit"]["viewer"] == "" and rules.PMAP["spokes.view"]["viewer"] == "y" and rules.PMAP["spokes.edit"]["admin"] == "y"   # the administrator sets the desk up and tests it


def test_roles_are_additive():
    g = rules.grant("post.edit", [("viewer", None), ("contrib", "lca")])
    assert not g.full and g.units == {"lca"} and g.allows(["lca"]) and not g.allows(["lim"])
    assert rules.grant("post.edit", [("contrib", "lca"), ("editor", None)]).full
    own = rules.grant("post.delete", [("editor", None)])
    assert own.allows(is_owner=True) and not own.allows(is_owner=False)
    assert not rules.grant("post.approve", [("admin", None)])


def test_entra_groups():
    assert roles_from_groups(["ESOCIAL-ADMIN", "ESOCIAL-CONTRIB-LCA", "Finance", "ESOCIAL-CONTRIB-"]) == [("admin", None), ("contrib", "lca")]


def test_consent_states():
    t = date(2026, 11, 26)
    assert rules.consent_state(False, None, t)["k"] == "na"
    assert rules.consent_state(True, None, t)["k"] == "none"
    assert rules.consent_state(True, date(2026, 11, 20), t)["k"] == "expired"
    assert rules.consent_state(True, date(2026, 12, 10), t) == {"k": "soon", "el": "Η συγκατάθεση λήγει σε 14 ημέρες", "en": "Consent expires in 14 days", "days": 14}
    assert rules.consent_state(True, date(2027, 6, 30), t)["k"] == "ok"


def test_kind_of():
    assert [rules.kind_of(n) for n in ("a.HEIC", "b.mov", "c.pdf", "d.pptx", "noext")] == ["image", "video", "pdf", "doc", "doc"]


def test_camp_calc_matches_prototype_sample():
    # "Prevention 2026" in the prototype, with TODAY = 26/11/2026
    stats = {"fb": [6, 212400, 7100, 2950], "ig": [5, 138000, 7900, 1480], "li": [2, 22100, 610, 240], "x": [4, 14800, 260, 190], "tt": [3, 88900, 5600, 910]}
    paid = {"fb": [1500, 820, 3110], "ig": [1000, 610, 2240], "tt": [800, 300, 1460]}
    r = rules.camp_calc("reach", 600000, date(2026, 10, 1), date(2026, 12, 31), stats, paid, 3, ["fb", "ig", "li", "x", "tt"], date(2026, 11, 26))
    assert r["reach"] == 476200 and r["budget"] == 3300 and r["spent"] == 1730 and r["paidClicks"] == 6810
    assert round(r["kpiPct"], 4) == 0.7937 and round(r["timePct"], 4) == round(56 / 91, 4) and round(r["cpc"], 3) == 0.254
