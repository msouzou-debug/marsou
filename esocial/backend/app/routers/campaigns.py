"""Campaigns across networks, with target, budget and spend (brief 4.5), and the ideas list (4.11)."""
from datetime import date
from typing import Optional

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import adspend, audit, auth, rules
from ..common import iso, post_out, today
from ..config import settings
from ..db import get_db
from ..models import Account, AdCampaign, Campaign, CampaignBudget, Idea, IdeaVote, Metric, Post, User

router = APIRouter(prefix="/api", tags=["campaigns"])


def _stats(db: Session, c: Campaign) -> dict:
    """{network: [posts, reach, eng, clicks]} from the metrics of the campaign's posts."""
    out: dict[str, list] = {}
    posts = db.scalars(select(Post).where(Post.campaign_id == c.id, Post.status == "published")).unique().all()
    for p in posts:
        for n in {a.network for a in p.accounts}:
            out.setdefault(n, [0, 0, 0, 0])[0] += 1
    if posts:
        rows = db.execute(select(Metric.network, Metric.metric, func.sum(Metric.value))
                          .where(Metric.post_id.in_([p.id for p in posts])).group_by(Metric.network, Metric.metric))
        idx = {"reach": 1, "eng": 2, "clicks": 3}
        for net, metric, value in rows:
            if metric in idx:
                out.setdefault(net, [0, 0, 0, 0])[idx[metric]] += value
    return out


def camp_out(db: Session, c: Campaign) -> dict:
    stats = _stats(db, c)
    paid = {b.network: [b.budget, b.spent, b.paid_clicks] for b in c.budgets}
    planned = db.scalar(select(func.count(Post.id)).where(Post.campaign_id == c.id))
    return {
        "id": c.id, "name_el": c.name_el, "name_en": c.name_en, "goal_el": c.goal_el, "goal_en": c.goal_en,
        "start": c.start.isoformat(), "end": c.end.isoformat(), "owner": {"id": c.owner.id, "name": c.owner.name},
        "status": c.status, "kpi": c.kpi, "target": c.target, "hashtags": c.hashtags, "utm": c.utm, "audience": c.audience or "", "messages": c.messages or "",
        "accounts": [a.id for a in c.accounts], "paid": paid, "stats": stats,
        "imported": {b.network: iso(b.imported_at) for b in c.budgets if b.source == "import"},  # spend that comes from the ad accounts
        "calc": rules.camp_calc(c.kpi, c.target, c.start, c.end, stats, paid, planned, [a.network for a in c.accounts], today()),
    }


def _visible(user: User, c: Campaign) -> bool:
    g = auth.grant(user, "camp.view")
    return g.full or bool({a.unit_key for a in c.accounts} & g.units)


class BudgetIn(BaseModel):
    network: str
    budget: float = Field(0, ge=0)
    spent: float = Field(0, ge=0)
    paid_clicks: int = Field(0, ge=0)


class CampaignIn(BaseModel):
    name_el: str = Field(min_length=2, max_length=200)
    name_en: str = ""
    goal_el: str = ""
    goal_en: str = ""
    start: date
    end: date
    status: str = Field("planned", pattern="^(planned|active|done)$")
    kpi: str = Field("reach", pattern="^(reach|eng|clicks)$")
    target: float = Field(0, ge=0)
    hashtags: str = ""
    utm: str = Field("", pattern=r"^[A-Za-z0-9_\-]*$")
    audience: str = Field("", max_length=1000)
    messages: str = Field("", max_length=2000)
    accounts: list[int] = []
    budgets: list[BudgetIn] = []


def _fill(db: Session, c: Campaign, body: CampaignIn):
    if body.end < body.start:
        raise HTTPException(422, "The end date is before the start date")
    for f in ("name_el", "name_en", "goal_el", "goal_en", "start", "end", "status", "kpi", "target", "hashtags", "utm", "audience", "messages"):
        setattr(c, f, getattr(body, f))
    accs = db.scalars(select(Account).where(Account.id.in_(body.accounts))).all()
    if len(accs) != len(set(body.accounts)):
        raise HTTPException(422, "Unknown account")
    c.accounts = sorted(accs, key=lambda a: a.id)
    if any(b.network not in rules.NETS for b in body.budgets) or len({b.network for b in body.budgets}) != len(body.budgets):
        raise HTTPException(422, "One budget line per network")
    old = {b.network: b for b in c.budgets}
    # a line whose spend comes from the ad accounts stays, and its spend and clicks cannot be typed over
    c.budgets = [b for b in c.budgets if b.network in {x.network for x in body.budgets} or b.source == "import"]
    for b in body.budgets:
        row = old.get(b.network)
        if not row:
            row = CampaignBudget(network=b.network)
            c.budgets.append(row)
        row.budget = b.budget
        if row.source != "import":
            row.spent, row.paid_clicks = b.spent, b.paid_clicks


@router.get("/campaigns")
def list_campaigns(user: User = Depends(auth.require("camp.view")), db: Session = Depends(get_db)):
    return [camp_out(db, c) for c in db.scalars(select(Campaign).order_by(Campaign.start)).unique() if _visible(user, c)]


@router.get("/campaigns/{cid}")
def get_campaign(cid: int, user: User = Depends(auth.require("camp.view")), db: Session = Depends(get_db)):
    c = db.get(Campaign, cid)
    if not c or not _visible(user, c):
        raise HTTPException(404, "Campaign not found")
    out = camp_out(db, c)
    g = auth.grant(user, "post.view")
    posts = db.scalars(select(Post).where(Post.campaign_id == c.id).order_by(Post.scheduled_at)).unique()
    out["posts"] = [post_out(db, p, user) for p in posts if g.full or {a.unit_key for a in p.accounts} & g.units]
    return out


@router.post("/campaigns", status_code=201)
def create_campaign(body: CampaignIn, user: User = Depends(auth.require("camp.edit")), db: Session = Depends(get_db)):
    c = Campaign(owner_id=user.id)
    _fill(db, c, body)
    db.add(c)
    db.flush()
    db.refresh(c)
    audit.log(db, user, "campaign.create", "campaign", c.id, None, body.model_dump(mode="json"))
    return camp_out(db, c)


@router.put("/campaigns/{cid}")
def update_campaign(cid: int, body: CampaignIn, user: User = Depends(auth.require("camp.edit")), db: Session = Depends(get_db)):
    c = db.get(Campaign, cid)
    if not c:
        raise HTTPException(404, "Campaign not found")
    before = camp_out(db, c)
    _fill(db, c, body)
    db.flush()
    audit.log(db, user, "campaign.update", "campaign", c.id,
              {k: before[k] for k in ("name_el", "start", "end", "status", "kpi", "target", "paid", "accounts")}, body.model_dump(mode="json"))
    return camp_out(db, c)


# ---------------- spend from the ad accounts ----------------
def _ad_out(a: AdCampaign) -> dict:
    dated = [r for r in a.rows if r.start]
    last = max(a.rows, key=lambda r: r.created_at) if a.rows else None
    return {"id": a.id, "network": a.network, "name": a.name, "campaign_id": a.campaign_id, "skip": a.skip,
            "spent": round(sum(r.spent for r in a.rows), 2), "clicks": sum(r.clicks for r in a.rows), "impressions": sum(r.impressions for r in a.rows),
            "start": min(r.start for r in dated).isoformat() if dated else None, "end": max(r.end for r in dated).isoformat() if dated else None,
            "source": last.source if last else "", "filename": last.filename if last else "", "at": iso(last.created_at) if last else None,
            "by": last.created_by if last else ""}


@router.get("/adspend")
def ad_list(user: User = Depends(auth.require("camp.edit")), db: Session = Depends(get_db)):
    rows = db.scalars(select(AdCampaign).order_by(AdCampaign.network, AdCampaign.name)).unique().all()
    return {"items": [_ad_out(a) for a in rows], "platforms": {k: {"name": v[0], "network": v[1]} for k, v in adspend.PLATFORMS.items()},
            "campaigns": [{"id": c.id, "name_el": c.name_el, "name_en": c.name_en} for c in db.scalars(select(Campaign).order_by(Campaign.start.desc())).unique()],
            "meta": {"on": settings.meta_ads, "run": adspend.last_run(db)}}


@router.post("/adspend/import")
def ad_import(file: UploadFile = File(...), platform: str = Form(...), commit: bool = Form(False), links: str = Form("{}"),
              user: User = Depends(auth.require("camp.edit")), db: Session = Depends(get_db)):
    """Takes the export file of an ad platform. commit=false shows each ad campaign with its spend and the eSocial campaign
    it is paired with (remembered, or suggested when the names are the same). commit=true stores the figures; `links` is
    {"network|name key": campaign id, or 0 for "not an eSocial campaign"}. A line left without a pairing is kept and can be paired later."""
    raw = file.file.read(20_000_001)
    if len(raw) > 20_000_000:
        raise HTTPException(413, "The file is over 20 MB")
    name = (file.filename or "file.csv")[:300]
    try:
        parsed = adspend.parse(raw, name, platform)
        pick = {str(k): int(v) for k, v in json.loads(links or "{}").items()}
    except adspend.AdError as e:
        raise HTTPException(422, str(e))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(422, "Bad pairing list")
    known = {(a.network, a.key): a for a in db.scalars(select(AdCampaign)).unique()}
    if not commit:
        for it in parsed["items"]:
            a = known.get((it["network"], it["key"]))
            it.update(ref=it["network"] + "|" + it["key"], known=bool(a and (a.campaign_id or a.skip)), campaign_id=a.campaign_id if a else None,
                      skip=bool(a and a.skip), suggest=None if a and (a.campaign_id or a.skip) else adspend.suggest(db, it["name"]),
                      held=round(sum(r.spent for r in a.rows), 2) if a else None,
                      start=it["start"].isoformat() if it["start"] else None, end=it["end"].isoformat() if it["end"] else None)
        return {"filename": name, "platform": platform, **parsed}
    ids = {c.id for c in db.scalars(select(Campaign)).unique()}
    if any(v and v not in ids for v in pick.values()):
        raise HTTPException(422, "Unknown campaign")
    touched, total = set(), 0.0
    for it in parsed["items"]:
        ad = adspend.store(db, it, "file", name, user.email)
        ref = it["network"] + "|" + it["key"]
        if ref in pick:
            touched.add((ad.campaign_id, ad.network))  # the campaign it leaves
            ad.campaign_id, ad.skip = (pick[ref] or None), pick[ref] == 0
        touched.add((ad.campaign_id, ad.network))
        total += it["spent"]
    for cid, net in touched:
        adspend.apply(db, cid, net)
    audit.log(db, user, "adspend.import", "adspend", None, None,
              {"file": name, "platform": platform, "lines": len(parsed["items"]), "spent": round(total, 2), "paired": {k: v for k, v in pick.items()}})
    return {"stored": len(parsed["items"]), "spent": round(total, 2)}


class AdLinkIn(BaseModel):
    campaign_id: Optional[int] = None
    skip: bool = False


@router.put("/adspend/{aid}")
def ad_link(aid: int, body: AdLinkIn, user: User = Depends(auth.require("camp.edit")), db: Session = Depends(get_db)):
    a = db.get(AdCampaign, aid)
    if not a:
        raise HTTPException(404, "Not found")
    if body.campaign_id and not db.get(Campaign, body.campaign_id):
        raise HTTPException(422, "Unknown campaign")
    before = {"campaign_id": a.campaign_id, "skip": a.skip}
    old = a.campaign_id
    a.campaign_id, a.skip = (None if body.skip else body.campaign_id), body.skip
    adspend.apply(db, old, a.network)
    adspend.apply(db, a.campaign_id, a.network)
    audit.log(db, user, "adspend.pair", "adspend", a.id, before, {"name": a.name, "campaign_id": a.campaign_id, "skip": a.skip})
    return _ad_out(a)


@router.delete("/adspend/{aid}")
def ad_delete(aid: int, user: User = Depends(auth.require("camp.edit")), db: Session = Depends(get_db)):
    """Takes out an ad campaign that was loaded by mistake, with its figures. The eSocial campaign goes back to what remains."""
    a = db.get(AdCampaign, aid)
    if not a:
        raise HTTPException(404, "Not found")
    before, cid, net = _ad_out(a), a.campaign_id, a.network
    db.delete(a)
    adspend.apply(db, cid, net)
    audit.log(db, user, "adspend.delete", "adspend", aid, before, None)
    return {"ok": True}


@router.post("/adspend/collect")
def ad_collect(user: User = Depends(auth.require("camp.edit")), db: Session = Depends(get_db)):
    if not settings.meta_ads:
        raise HTTPException(409, "Reading spend from Meta is switched off in the settings")
    out = adspend.collect_meta(db)
    audit.log(db, user, "adspend.collect", "adspend", None, None, {k: out.get(k) for k in ("ok", "campaigns", "error")})
    return out


# ---------------- ideas ----------------
def idea_out(i: Idea, user: User) -> dict:
    return {"id": i.id, "title": i.title, "notes": i.notes, "link": i.link, "networks": i.networks or [], "unit": i.unit_key,
            "author": i.author.name, "votes": len(i.votes), "voted": any(v.user_id == user.id for v in i.votes),
            "converted_post_id": i.converted_post_id}


class IdeaIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    notes: str = Field("", max_length=4000)
    link: str = Field("", max_length=500, pattern=r"^(https?://\S+)?$")
    networks: list[str] = []


def _idea_unit(user: User) -> str:
    g = auth.grant(user, "idea.add")
    return "central" if g.full else sorted(g.units)[0]


@router.get("/ideas")
def list_ideas(user: User = Depends(auth.require("post.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Idea).order_by(Idea.id.desc())).unique().all()
    return sorted((idea_out(i, user) for i in rows), key=lambda x: -x["votes"])


@router.post("/ideas", status_code=201)
def add_idea(body: IdeaIn, user: User = Depends(auth.require("idea.add")), db: Session = Depends(get_db)):
    if any(n not in rules.NETS for n in body.networks):
        raise HTTPException(422, "Unknown network")
    i = Idea(title=body.title, notes=body.notes, link=body.link, networks=body.networks, author_id=user.id, unit_key=_idea_unit(user))
    db.add(i)
    db.flush()
    db.refresh(i)
    audit.log(db, user, "idea.create", "idea", i.id, None, body.model_dump())
    return idea_out(i, user)


@router.post("/ideas/{iid}/vote")
def vote(iid: int, user: User = Depends(auth.require("idea.add")), db: Session = Depends(get_db)):
    i = db.get(Idea, iid)
    if not i:
        raise HTTPException(404, "Idea not found")
    mine = next((v for v in i.votes if v.user_id == user.id), None)
    if mine:
        i.votes.remove(mine)
    else:
        i.votes.append(IdeaVote(user_id=user.id))
    db.flush()
    audit.log(db, user, "idea.vote", "idea", i.id, None, {"voted": not mine})
    return idea_out(i, user)


@router.post("/ideas/{iid}/convert", status_code=201)
def convert(iid: int, user: User = Depends(auth.require("post.edit")), db: Session = Depends(get_db)):
    """An idea becomes a draft post in one click."""
    i = db.get(Idea, iid)
    if not i:
        raise HTTPException(404, "Idea not found")
    edit = auth.grant(user, "post.edit")
    accs = [a for a in db.scalars(select(Account).order_by(Account.id))
            if a.network in (i.networks or []) and (a.unit_key in edit.units if not edit.full else a.unit_key == "central")]
    post = Post(owner_id=user.id, text_el=i.title + ("\n\n" + i.notes if i.notes else ""), text_en="", formats={}, checks={})
    post.accounts = accs
    db.add(post)
    db.flush()
    i.converted_post_id = post.id
    audit.log(db, user, "idea.convert", "idea", i.id, None, {"post": post.id})
    return {"post_id": post.id}
