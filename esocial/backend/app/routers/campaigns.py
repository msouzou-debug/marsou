"""Campaigns across networks, with target, budget and spend (brief 4.5), and the ideas list (4.11)."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, auth, rules
from ..common import post_out, today
from ..db import get_db
from ..models import Account, Campaign, CampaignBudget, Idea, IdeaVote, Metric, Post, User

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
        "status": c.status, "kpi": c.kpi, "target": c.target, "hashtags": c.hashtags, "utm": c.utm,
        "accounts": [a.id for a in c.accounts], "paid": paid, "stats": stats,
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
    accounts: list[int] = []
    budgets: list[BudgetIn] = []


def _fill(db: Session, c: Campaign, body: CampaignIn):
    if body.end < body.start:
        raise HTTPException(422, "The end date is before the start date")
    for f in ("name_el", "name_en", "goal_el", "goal_en", "start", "end", "status", "kpi", "target", "hashtags", "utm"):
        setattr(c, f, getattr(body, f))
    accs = db.scalars(select(Account).where(Account.id.in_(body.accounts))).all()
    if len(accs) != len(set(body.accounts)):
        raise HTTPException(422, "Unknown account")
    c.accounts = sorted(accs, key=lambda a: a.id)
    if any(b.network not in rules.NETS for b in body.budgets) or len({b.network for b in body.budgets}) != len(body.budgets):
        raise HTTPException(422, "One budget line per network")
    old = {b.network: b for b in c.budgets}
    c.budgets = [b for b in c.budgets if b.network in {x.network for x in body.budgets}]
    for b in body.budgets:
        row = old.get(b.network)
        if not row:
            row = CampaignBudget(network=b.network)
            c.budgets.append(row)
        row.budget, row.spent, row.paid_clicks = b.budget, b.spent, b.paid_clicks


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
