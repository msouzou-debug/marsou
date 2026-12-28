"""Data model, from the build brief section 8 (v1 entities only)."""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, BigInteger, Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, UTCDateTime, now


class Unit(Base):
    __tablename__ = "units"
    key: Mapped[str] = mapped_column(String(20), primary_key=True)
    name_el: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str] = mapped_column(String(120))


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    entra_oid: Mapped[Optional[str]] = mapped_column(String(64), unique=True)
    username: Mapped[Optional[str]] = mapped_column(String(100), unique=True)  # Windows (AD) user name, lower case
    password_hash: Mapped[Optional[str]] = mapped_column(String(300))  # only for local accounts; AD users have none
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # temporary password set by the administrator
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    lang: Mapped[str] = mapped_column(String(2), default="el")
    last_login: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    roles: Mapped[list["UserRole"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role", "unit_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20))
    unit_key: Mapped[Optional[str]] = mapped_column(ForeignKey("units.key"))  # only for contributors
    granted_by: Mapped[Optional[str]] = mapped_column(String(200))
    granted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    network: Mapped[str] = mapped_column(String(10))
    name_el: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[Optional[str]] = mapped_column(String(120))
    unit_key: Mapped[str] = mapped_column(ForeignKey("units.key"))
    status: Mapped[str] = mapped_column(String(20), default="manual")  # manual until connected in v2
    url: Mapped[Optional[str]] = mapped_column(String(300))  # public address of the page or profile
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    token_enc: Mapped[Optional[str]] = mapped_column(Text)  # v2, stored encrypted


class PostAccount(Base):
    __tablename__ = "post_accounts"
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)


class PostAsset(Base):
    __tablename__ = "post_assets"
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0)


class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[Optional[int]] = mapped_column(ForeignKey("campaigns.id"))
    text_el: Mapped[str] = mapped_column(Text, default="")
    text_en: Mapped[str] = mapped_column(Text, default="")
    formats: Mapped[dict] = mapped_column(JSON, default=dict)  # {network: format}
    checks: Mapped[dict] = mapped_column(JSON, default=dict)  # {pd, cl, un}: the three mandatory checks
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False)  # medical claim / patient / sensitive topic
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    version: Mapped[int] = mapped_column(Integer, default=1)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    submitted_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    reminded_version: Mapped[Optional[int]] = mapped_column(Integer)  # 24-hour reminder already sent for this version
    health_day_id: Mapped[Optional[int]] = mapped_column(ForeignKey("health_days.id", ondelete="SET NULL"), nullable=True)  # the calendar date this post is for
    event_id: Mapped[Optional[int]] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"), nullable=True, index=True)  # the event this post is about
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, onupdate=now)

    owner: Mapped[User] = relationship(foreign_keys=[owner_id], lazy="joined")
    accounts: Mapped[list[Account]] = relationship(secondary="post_accounts", lazy="selectin", order_by=Account.id)
    asset_links: Mapped[list[PostAsset]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by=PostAsset.position
    )


class PostVersion(Base):
    """Snapshot of each submitted version, so the approver can see what changed."""

    __tablename__ = "post_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class PostComment(Base):
    __tablename__ = "post_comments"
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    user: Mapped[User] = relationship(lazy="joined")


class Approval(Base):
    """One row per workflow step: who, when, which version (brief 4.3). Never updated."""

    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    stage: Mapped[int] = mapped_column(Integer, default=1)
    action: Mapped[str] = mapped_column(String(20))  # submit|approve|changes|reject|moved|extsent|extok|extchanges|published
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    actor: Mapped[str] = mapped_column(String(200))  # display name, or the external reviewer
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class ExternalReview(Base):
    """Not in use: external approval by link was removed on 01/12/2026 (owner's decision). The table stays for history."""

    __tablename__ = "external_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    email: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(120))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    otp_hash: Mapped[Optional[str]] = mapped_column(String(64))
    otp_expires: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    otp_attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    decision: Mapped[Optional[str]] = mapped_column(String(20))
    comment: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class Consent(Base):
    __tablename__ = "consents"
    id: Mapped[int] = mapped_column(primary_key=True)
    person_ref: Mapped[str] = mapped_column(String(200), default="")  # a reference, never health data
    form_key: Mapped[Optional[str]] = mapped_column(String(300))
    form_filename: Mapped[Optional[str]] = mapped_column(String(300))
    scope: Mapped[str] = mapped_column(String(300), default="")
    valid_from: Mapped[Optional[date]] = mapped_column(Date)
    valid_to: Mapped[date] = mapped_column(Date)


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    name_el: Mapped[str] = mapped_column(String(300))
    name_en: Mapped[str] = mapped_column(String(300), default="")
    storage_key: Mapped[str] = mapped_column(String(300))
    thumb_key: Mapped[Optional[str]] = mapped_column(String(300))
    filename: Mapped[str] = mapped_column(String(300))
    mime: Mapped[str] = mapped_column(String(120), default="application/octet-stream")
    kind: Mapped[str] = mapped_column(String(10))  # image|video|pdf|doc
    size: Mapped[int] = mapped_column(BigInteger().with_variant(Integer(), "sqlite"))
    source: Mapped[str] = mapped_column(String(20), default="pc")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    unit_key: Mapped[str] = mapped_column(ForeignKey("units.key"))
    alt_el: Mapped[str] = mapped_column(Text, default="")
    alt_en: Mapped[str] = mapped_column(Text, default="")
    has_people: Mapped[bool] = mapped_column(Boolean, default=False)
    # SHSO staff (e.g. a doctor's profile): Marketing holds the consent, no form is attached. Who ticked it is kept.
    staff: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    staff_by: Mapped[str] = mapped_column(String(200), default="", server_default="")
    captions: Mapped[bool] = mapped_column(Boolean, default=False)
    captions_key: Mapped[Optional[str]] = mapped_column(String(300))
    brand: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # the Logos folder: approved logos; the card maker takes them from here
    design: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # the Graphic designer folder: finished artwork from the designer
    guide: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # a brand guidelines document
    # copy in the format the networks take (MP4 or JPG); the original file is always kept
    rendition_key: Mapped[Optional[str]] = mapped_column(String(300))
    rendition_mime: Mapped[Optional[str]] = mapped_column(String(120))
    convert_status: Mapped[str] = mapped_column(String(10), default="none", server_default="none")  # none|pending|done|failed
    convert_error: Mapped[Optional[str]] = mapped_column(Text)
    consent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("consents.id"))
    # a card drawn by eSocial from a library photo: it shares the photo's consent and goes when the photo goes
    made_from: Mapped[Optional[int]] = mapped_column(ForeignKey("assets.id", ondelete="SET NULL"), nullable=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    consent: Mapped[Optional[Consent]] = relationship(lazy="joined")


class CampaignAccount(Base):
    __tablename__ = "campaign_accounts"
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)


class Campaign(Base):
    __tablename__ = "campaigns"
    id: Mapped[int] = mapped_column(primary_key=True)
    name_el: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str] = mapped_column(String(200), default="")
    goal_el: Mapped[str] = mapped_column(Text, default="")
    goal_en: Mapped[str] = mapped_column(Text, default="")
    start: Mapped[date] = mapped_column(Date)
    end: Mapped[date] = mapped_column(Date)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(20), default="planned")  # planned|active|done
    kpi: Mapped[str] = mapped_column(String(10), default="reach")  # reach|eng|clicks
    target: Mapped[float] = mapped_column(Float, default=0)
    hashtags: Mapped[str] = mapped_column(String(500), default="")
    utm: Mapped[str] = mapped_column(String(100), default="")
    audience: Mapped[str] = mapped_column(Text, default="", server_default="")   # who the campaign speaks to
    messages: Mapped[str] = mapped_column(Text, default="", server_default="")   # the two or three things every post should carry
    owner: Mapped[User] = relationship(lazy="joined")
    accounts: Mapped[list[Account]] = relationship(secondary="campaign_accounts", lazy="selectin", order_by=Account.id)
    budgets: Mapped[list["CampaignBudget"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class CampaignBudget(Base):
    __tablename__ = "campaign_budgets"
    __table_args__ = (UniqueConstraint("campaign_id", "network"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    network: Mapped[str] = mapped_column(String(10))
    budget: Mapped[float] = mapped_column(Float, default=0)
    spent: Mapped[float] = mapped_column(Float, default=0)
    paid_clicks: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(20), default="manual")  # manual | import (figures come from the ad accounts)
    imported_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)


class AdCampaign(Base):
    """A campaign as the ad platform names it, paired once with an eSocial campaign and remembered."""
    __tablename__ = "ad_campaigns"
    __table_args__ = (UniqueConstraint("network", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    network: Mapped[str] = mapped_column(String(10))
    key: Mapped[str] = mapped_column(String(300))  # the name, folded: no accents, lower case
    name: Mapped[str] = mapped_column(String(300))
    campaign_id: Mapped[Optional[int]] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    skip: Mapped[bool] = mapped_column(Boolean, default=False)  # not an eSocial campaign: kept, never asked again
    rows: Mapped[list["AdSpend"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class AdSpend(Base):
    """What one file (or one read from Meta) says an ad campaign cost over a period. No dates = its whole life."""
    __tablename__ = "ad_spend"
    id: Mapped[int] = mapped_column(primary_key=True)
    ad_campaign_id: Mapped[int] = mapped_column(ForeignKey("ad_campaigns.id", ondelete="CASCADE"), index=True)
    start: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    spent: Mapped[float] = mapped_column(Float, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    impressions: Mapped[int] = mapped_column(BigInteger, default=0)
    source: Mapped[str] = mapped_column(String(10), default="file")  # file | meta
    filename: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    created_by: Mapped[str] = mapped_column(String(200), default="")


class Metric(Base):
    """Results per post and network. Filled by the CSV import (next build step) or the APIs (v2)."""

    __tablename__ = "metrics"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id"))
    post_id: Mapped[Optional[int]] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    network: Mapped[str] = mapped_column(String(10))
    date: Mapped[date] = mapped_column(Date)
    metric: Mapped[str] = mapped_column(String(20))  # reach|eng|clicks|followers
    value: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(10), default="csv")
    level: Mapped[str] = mapped_column(String(5), default="post", server_default="post")  # post | day
    ext_id: Mapped[Optional[str]] = mapped_column(String(120))  # the network's own post id
    label: Mapped[Optional[str]] = mapped_column(String(300))  # start of the post text, from the CSV
    import_id: Mapped[Optional[int]] = mapped_column(ForeignKey("stat_imports.id", ondelete="CASCADE"))


class StatImport(Base):
    """One uploaded network CSV. Kept so a report can be traced back to its file."""

    __tablename__ = "stat_imports"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    filename: Mapped[str] = mapped_column(String(300))
    level: Mapped[str] = mapped_column(String(5))
    rows: Mapped[int] = mapped_column(Integer)
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    totals: Mapped[dict] = mapped_column(JSON)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class Idea(Base):
    __tablename__ = "ideas"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    notes: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(500), default="")
    networks: Mapped[list] = mapped_column(JSON, default=list)
    unit_key: Mapped[str] = mapped_column(ForeignKey("units.key"), default="central")
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    converted_post_id: Mapped[Optional[int]] = mapped_column(ForeignKey("posts.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    author: Mapped[User] = relationship(lazy="joined")
    votes: Mapped[list["IdeaVote"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class IdeaVote(Base):
    __tablename__ = "idea_votes"
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)


class HealthDay(Base):
    """Health awareness days shown in the calendar. Repeats every year on month/day."""

    __tablename__ = "health_days"
    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[int] = mapped_column(Integer)
    day: Mapped[int] = mapped_column(Integer)
    name_el: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str] = mapped_column(String(200))


class AuditLog(Base):
    """Append-only. On PostgreSQL a trigger (see migration 0001) rejects UPDATE and DELETE."""

    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    actor: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[Optional[str]] = mapped_column(String(40))
    before: Mapped[Optional[dict]] = mapped_column(JSON)
    after: Mapped[Optional[dict]] = mapped_column(JSON)


class EmailOutbox(Base):
    __tablename__ = "email_outbox"
    id: Mapped[int] = mapped_column(primary_key=True)
    to: Mapped[str] = mapped_column(String(300))
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    sent_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    error: Mapped[Optional[str]] = mapped_column(Text)


class PostTemplate(Base):
    """Starting texts for recurring posts (brief 4.2). The administrator edits them."""

    __tablename__ = "post_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name_el: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str] = mapped_column(String(120), default="")
    text_el: Mapped[str] = mapped_column(Text)
    text_en: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    card: Mapped[str] = mapped_column(String(10), default="", server_default="")  # doctor | equipment: the caption of that card, not offered in the template list


class ReportSchedule(Base):
    """A statistics report sent by e-mail every week or month (brief 4.7)."""

    __tablename__ = "report_schedules"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    frequency: Mapped[str] = mapped_column(String(10))  # weekly | monthly
    formats: Mapped[list] = mapped_column(JSON, default=list)  # pdf, xlsx, pptx, html
    lang: Mapped[str] = mapped_column(String(2), default="el")
    compare: Mapped[str] = mapped_column(String(10), default="prev", server_default="prev")  # prev | year | none
    include_team: Mapped[bool] = mapped_column(Boolean, default=True)  # every active editor, approver and administrator
    recipients: Mapped[list] = mapped_column(JSON, default=list)  # extra e-mail addresses
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_period_end: Mapped[Optional[date]] = mapped_column(Date)  # the last period already sent
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class ShareLink(Base):
    """A statistics report that opens without sign-in, until it expires or is revoked (brief 4.7)."""

    __tablename__ = "share_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    params: Mapped[dict] = mapped_column(JSON)  # start, end, account_id, lang, compare, compare_start, compare_end
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    views: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class ShortLink(Base):
    """Short address for a link in a post, with the campaign's UTM tags added (brief 4.2)."""

    __tablename__ = "short_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True)
    url: Mapped[str] = mapped_column(String(2000))
    campaign_id: Mapped[Optional[int]] = mapped_column(ForeignKey("campaigns.id"))
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class AccessReview(Base):
    """Quarterly list of who has access, confirmed by Marketing (rights matrix decision of 26/11/2026)."""

    __tablename__ = "access_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    quarter: Mapped[str] = mapped_column(String(7))  # 2026-Q4
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    generated_by: Mapped[str] = mapped_column(String(200))
    users: Mapped[list] = mapped_column(JSON)
    signed_by: Mapped[Optional[str]] = mapped_column(String(200))
    signed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)


class UserToken(Base):
    """The signed-in user's Microsoft Graph tokens for the OneDrive / SharePoint file picker, encrypted."""

    __tablename__ = "user_tokens"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    access_enc: Mapped[str] = mapped_column(Text)
    refresh_enc: Mapped[Optional[str]] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)


class ArchiveOutbox(Base):
    """Records waiting to go to eArchive (the Organisation's document archive), sent one at a time by the worker.
    Same pattern as eFinance: a business event writes a row; files are fingerprinted when the event happens."""

    __tablename__ = "archive_outbox"
    id: Mapped[int] = mapped_column(primary_key=True)
    module: Mapped[str] = mapped_column(String(40))  # published_post | audit_log
    source_ref: Mapped[str] = mapped_column(String(120), unique=True)
    meta: Mapped[dict] = mapped_column(JSON)  # everything but outbox_id and sent_at
    files: Mapped[list] = mapped_column(JSON)  # [{kind, part_name, filename, mime, size, sha256, origin, key}]
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | sent | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[Optional[str]] = mapped_column(Text)
    protocol_number: Mapped[Optional[str]] = mapped_column(String(80))
    post_id: Mapped[Optional[int]] = mapped_column(ForeignKey("posts.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    sent_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)


class Statement(Base):
    """What the spokesperson said, where and when, so the agreed wording can be found and used again."""
    __tablename__ = "statements"
    id: Mapped[int] = mapped_column(primary_key=True)
    said_on: Mapped[date] = mapped_column(Date, index=True)
    channel: Mapped[str] = mapped_column(String(10), default="press")  # tv|radio|press|online|social|release|other
    outlet: Mapped[str] = mapped_column(String(200), default="")
    topic: Mapped[str] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(500), default="")
    speaker: Mapped[str] = mapped_column(String(200), default="")
    inbox_item_id: Mapped[Optional[int]] = mapped_column(ForeignKey("inbox_items.id", ondelete="SET NULL"), nullable=True)
    file_key: Mapped[str] = mapped_column(String(300), default="", server_default="")    # the statement as issued (Word or PDF), kept with the record
    file_name: Mapped[str] = mapped_column(String(200), default="", server_default="")
    file_mime: Mapped[str] = mapped_column(String(100), default="", server_default="")
    tone: Mapped[str] = mapped_column(String(3), default="", server_default="")  # pos | neu | neg, what kind of news the statement is for SHSO
    tone_by: Mapped[str] = mapped_column(String(5), default="", server_default="")  # ai | user | tried
    event_id: Mapped[Optional[int]] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"), nullable=True, index=True)  # said at this event
    created_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class Event(Base):
    """An event the Organisation holds or takes part in: what is planned, who is invited, what was done and what came of it."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(10), default="other")   # inaug|donation|press|seminar|awareness|visit|other
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    ends_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    place: Mapped[str] = mapped_column(String(300), default="")
    unit_key: Mapped[str] = mapped_column(ForeignKey("units.key"), default="shso")
    organiser: Mapped[str] = mapped_column(String(200), default="")
    speaker: Mapped[str] = mapped_column(String(200), default="")     # who speaks for the Organisation
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="planned")   # planned|done|cancelled
    checklist: Mapped[list] = mapped_column(JSON, default=list)   # [{el, en} or {text}, done, by, at]
    attendees: Mapped[list] = mapped_column(JSON, default=list)   # [{name, org, email, status: invited|yes|no|came}]
    keywords: Mapped[str] = mapped_column(String(300), default="")   # words that find the event in the listening items, comma separated
    summary: Mapped[str] = mapped_column(Text, default="")           # after the event: what happened, in a few lines
    folder_id: Mapped[Optional[int]] = mapped_column(ForeignKey("folders.id", ondelete="SET NULL"), nullable=True)   # its folder in the library, under the team folder "Events"
    created_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, onupdate=now)


class QaItem(Base):
    """A prepared line: the question the media ask on a subject and the Organisation's agreed answer."""
    __tablename__ = "qa_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String(200), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    template: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")   # starter wording or gaps: not an agreed answer yet
    holding: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")    # a holding line: what may be said until the full answer is ready
    approved_by: Mapped[str] = mapped_column(String(200), default="", server_default="")  # who cleared the holding line
    valid_until: Mapped[Optional[date]] = mapped_column(Date, nullable=True)             # after this day the holding line is no longer offered
    updated_by: Mapped[str] = mapped_column(String(200), default="")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class Enquiry(Base):
    """A journalist's question and the time by which an answer is due."""
    __tablename__ = "enquiries"
    id: Mapped[int] = mapped_column(primary_key=True)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, index=True)
    journalist: Mapped[str] = mapped_column(String(200), default="")
    outlet: Mapped[str] = mapped_column(String(200), default="")
    contact: Mapped[str] = mapped_column(String(200), default="")  # phone or e-mail; blanked after the retention period
    topic: Mapped[str] = mapped_column(String(200))
    question: Mapped[str] = mapped_column(Text)
    deadline: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open|answered|declined
    answer: Mapped[str] = mapped_column(Text, default="")
    draft: Mapped[str] = mapped_column(Text, default="", server_default="")  # the reply being prepared; "answer" is what was sent
    closed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    closed_by: Mapped[str] = mapped_column(String(200), default="")
    created_by: Mapped[str] = mapped_column(String(200), default="")
    tone: Mapped[str] = mapped_column(String(3), default="", server_default="")  # pos | neu | neg, of the question towards SHSO
    tone_by: Mapped[str] = mapped_column(String(5), default="", server_default="")  # ai | user | tried
    owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # who is preparing the answer
    notes: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)  # [{at, by, text}], internal
    owner: Mapped[Optional[User]] = relationship(lazy="joined")


class AppSetting(Base):
    """A connection setting saved from the Settings screen. It wins over the settings file. Secrets are encrypted."""

    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[Optional[str]] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class BoardNote(Base):
    """The weekly note to the Board on what occupied the Organisation in the media. One per week; the spokesperson edits the draft."""
    __tablename__ = "board_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    week_start: Mapped[date] = mapped_column(Date)
    week_end: Mapped[date] = mapped_column(Date, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(10), default="draft", server_default="draft")   # draft | final
    items: Mapped[list] = mapped_column(JSON, default=list)   # [{cat, title, text, url, next, when, src}]
    made_by: Mapped[str] = mapped_column(String(10), default="rules", server_default="rules")  # ai | rules: who wrote the first draft
    edited: Mapped[bool] = mapped_column(Boolean, default=False)   # a person has changed the draft: do not write over it
    mailed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    updated_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, onupdate=now)


class InboxItem(Base):
    """A public comment under an SHSO post, or a mention of SHSO on a network or a news site (phase 2b and 3).
    Private messages are not brought in. The reply itself is written on the network; here it is tracked."""

    __tablename__ = "inbox_items"
    __table_args__ = (UniqueConstraint("source", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # comment | mention | news
    source: Mapped[str] = mapped_column(String(10))  # manual | meta | rss | sample
    external_id: Mapped[Optional[str]] = mapped_column(String(200))
    network: Mapped[Optional[str]] = mapped_column(String(10))
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    unit_key: Mapped[str] = mapped_column(ForeignKey("units.key"), default="central")
    url: Mapped[str] = mapped_column(String(800), default="")
    author: Mapped[str] = mapped_column(String(200), default="")
    text: Mapped[str] = mapped_column(Text, default="")
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    status: Mapped[str] = mapped_column(String(10), default="new", index=True)  # new | progress | answered | referred | closed
    category: Mapped[str] = mapped_column(String(12), default="")  # question | complaint | clinical | praise | spam | other
    assignee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    notes: Mapped[list] = mapped_column(JSON, default=list)  # [{at, by, text}], internal
    referred_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    referral_note: Mapped[str] = mapped_column(Text, default="")
    answered_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    answered_by: Mapped[Optional[str]] = mapped_column(String(200))
    tone: Mapped[str] = mapped_column(String(3), default="", server_default="")  # pos | neu | neg, towards SHSO
    tone_by: Mapped[str] = mapped_column(String(5), default="", server_default="")  # ai | user | tried (asked, no usable answer)
    alerted_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)  # when the spokesperson was told about a negative item
    assignee: Mapped[Optional[User]] = relationship(lazy="joined")


class Folder(Base):
    """A folder in the library: a user's own, or one the whole team sees (shared). It only groups files: the files
    stay in the library with their consent. A team folder with shelf "logo" is a group inside Logos."""

    __tablename__ = "folders"
    id: Mapped[int] = mapped_column(primary_key=True)
    # who made it; empty for the team folders eSocial came with
    owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("folders.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    name_en: Mapped[str] = mapped_column(String(80), default="", server_default="")   # shown in English mode; empty: the name as typed
    shared: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    shelf: Mapped[str] = mapped_column(String(10), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class FolderItem(Base):
    __tablename__ = "folder_items"
    folder_id: Mapped[int] = mapped_column(ForeignKey("folders.id", ondelete="CASCADE"), primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True)
