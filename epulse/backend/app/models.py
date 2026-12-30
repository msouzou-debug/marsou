"""Tables. ePulse stores daily aggregates only: no visitor identifiers, no IP addresses, no patient data.

Every fact row carries `origin`: "demo" (invented, always labelled on screen), or the connector that brought it
("ga4", "gsc", "gads", "meta", "file", "crawl", "psi"). Demo rows of a table are deleted when real rows arrive."""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, UTCDateTime, now


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[Optional[str]] = mapped_column(String(100), unique=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(300))  # local accounts only; scrypt
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    lang: Mapped[str] = mapped_column(String(2), default="el")
    last_login: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    roles: Mapped[list["UserRole"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20))  # admin | analyst | management
    granted_by: Mapped[Optional[str]] = mapped_column(String(200))
    granted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class AuditLog(Base):
    """Append-only. On PostgreSQL a trigger (migration 0001) rejects UPDATE and DELETE."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    actor: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[Optional[str]] = mapped_column(String(80))
    detail: Mapped[Optional[dict]] = mapped_column(JSON)


class Setting(Base):
    """Connection settings typed on the Data sources screen. Secrets are stored encrypted (see vault.py)."""
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    secret: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, onupdate=now)
    updated_by: Mapped[Optional[str]] = mapped_column(String(200))


class Page(Base):
    """The catalogue: what each website path is. Filled from the CMS, a crawl, or path rules (catalog.py)."""
    __tablename__ = "pages"
    path: Mapped[str] = mapped_column(String(300), primary_key=True)  # Greek path, without /en
    title_el: Mapped[str] = mapped_column(String(300), default="")
    title_en: Mapped[str] = mapped_column(String(300), default="")
    category: Mapped[str] = mapped_column(String(30), index=True)      # catalog.CATEGORIES key
    hospital: Mapped[Optional[str]] = mapped_column(String(30), index=True)
    health_centre: Mapped[Optional[str]] = mapped_column(String(40), index=True)
    district: Mapped[Optional[str]] = mapped_column(String(20))
    paid: Mapped[bool] = mapped_column(Boolean, default=False)         # information for non-beneficiaries / paid services
    origin: Mapped[str] = mapped_column(String(10), default="rules")
    manual: Mapped[bool] = mapped_column(Boolean, default=False)       # classified by a person: never overwritten


class _Fact:
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    origin: Mapped[str] = mapped_column(String(10), default="demo")


class Totals(Base, _Fact):
    """Unbroken site totals per day or per calendar month (users cannot be added up across rows of a breakdown)."""
    __tablename__ = "totals"
    __table_args__ = (UniqueConstraint("grain", "date"),)
    grain: Mapped[str] = mapped_column(String(5))  # day | month (date = first of month)
    users: Mapped[int] = mapped_column(Integer, default=0)
    new_users: Mapped[int] = mapped_column(Integer, default=0)
    returning_users: Mapped[int] = mapped_column(Integer, default=0)
    sessions: Mapped[int] = mapped_column(Integer, default=0)
    engaged_sessions: Mapped[int] = mapped_column(Integer, default=0)
    engagement_sec: Mapped[float] = mapped_column(Float, default=0)
    views: Mapped[int] = mapped_column(Integer, default=0)


class Traffic(Base, _Fact):
    __tablename__ = "traffic"
    channel: Mapped[str] = mapped_column(String(30), index=True)
    source: Mapped[str] = mapped_column(String(80), default="")
    medium: Mapped[str] = mapped_column(String(40), default="")
    campaign: Mapped[str] = mapped_column(String(120), default="")
    device: Mapped[str] = mapped_column(String(10))
    lang: Mapped[str] = mapped_column(String(5))
    country: Mapped[str] = mapped_column(String(60), default="Cyprus")
    district: Mapped[str] = mapped_column(String(20), default="")
    users: Mapped[int] = mapped_column(Integer, default=0)
    new_users: Mapped[int] = mapped_column(Integer, default=0)
    sessions: Mapped[int] = mapped_column(Integer, default=0)
    engaged_sessions: Mapped[int] = mapped_column(Integer, default=0)
    engagement_sec: Mapped[float] = mapped_column(Float, default=0)
    views: Mapped[int] = mapped_column(Integer, default=0)


class ChannelMonth(Base, _Fact):
    """One channel in one month, from a downloaded Google Analytics file (date = first of the month). Kept apart from
    `traffic` because it has no device, language or place. basis: session = the channel of each visit (Traffic
    acquisition report), first_user = the channel that first brought each user (User acquisition report)."""
    __tablename__ = "channel_months"
    basis: Mapped[str] = mapped_column(String(10))
    channel: Mapped[str] = mapped_column(String(30))
    users: Mapped[int] = mapped_column(Integer, default=0)
    new_users: Mapped[int] = mapped_column(Integer, default=0)
    returning_users: Mapped[int] = mapped_column(Integer, default=0)
    sessions: Mapped[int] = mapped_column(Integer, default=0)
    engaged_sessions: Mapped[int] = mapped_column(Integer, default=0)
    engagement_sec: Mapped[float] = mapped_column(Float, default=0)


class PageStat(Base, _Fact):
    __tablename__ = "page_stats"
    __table_args__ = (Index("ix_page_stats_path_date", "path", "date"),)
    path: Mapped[str] = mapped_column(String(300))
    device: Mapped[str] = mapped_column(String(10))
    lang: Mapped[str] = mapped_column(String(5))
    channel: Mapped[str] = mapped_column(String(30))
    views: Mapped[int] = mapped_column(Integer, default=0)
    users: Mapped[int] = mapped_column(Integer, default=0)
    sessions: Mapped[int] = mapped_column(Integer, default=0)
    engaged_sessions: Mapped[int] = mapped_column(Integer, default=0)
    engagement_sec: Mapped[float] = mapped_column(Float, default=0)
    entrances: Mapped[int] = mapped_column(Integer, default=0)
    exits: Mapped[int] = mapped_column(Integer, default=0)


class EventStat(Base, _Fact):
    __tablename__ = "event_stats"
    __table_args__ = (Index("ix_event_stats_event_date", "event", "date"),)
    event: Mapped[str] = mapped_column(String(40))
    path: Mapped[str] = mapped_column(String(300), default="")
    device: Mapped[str] = mapped_column(String(10), default="")
    lang: Mapped[str] = mapped_column(String(5), default="")
    channel: Mapped[str] = mapped_column(String(30), default="")
    count: Mapped[int] = mapped_column(Integer, default=0)


class HourStat(Base, _Fact):
    __tablename__ = "hour_stats"
    hour: Mapped[int] = mapped_column(Integer)
    sessions: Mapped[int] = mapped_column(Integer, default=0)


class TechStat(Base, _Fact):
    __tablename__ = "tech_stats"
    browser: Mapped[str] = mapped_column(String(40))
    device: Mapped[str] = mapped_column(String(10))
    users: Mapped[int] = mapped_column(Integer, default=0)


class SearchStat(Base, _Fact):
    """Google Search Console: one row per day, query and page. position_sum = position x impressions."""
    __tablename__ = "search_stats"
    __table_args__ = (Index("ix_search_stats_query", "query"),)
    query: Mapped[str] = mapped_column(String(200))
    path: Mapped[str] = mapped_column(String(300), default="")
    device: Mapped[str] = mapped_column(String(10), default="")
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    position_sum: Mapped[float] = mapped_column(Float, default=0)


class SiteSearch(Base, _Fact):
    __tablename__ = "site_search"
    term: Mapped[str] = mapped_column(String(200))
    searches: Mapped[int] = mapped_column(Integer, default=0)
    no_results: Mapped[int] = mapped_column(Integer, default=0)


class AdStat(Base, _Fact):
    __tablename__ = "ad_stats"
    platform: Mapped[str] = mapped_column(String(12))   # google | facebook | instagram | other
    campaign: Mapped[str] = mapped_column(String(160))
    landing: Mapped[str] = mapped_column(String(300), default="")
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    reach: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[float] = mapped_column(Float, default=0)
    conversions: Mapped[float] = mapped_column(Float, default=0)
    engagements: Mapped[int] = mapped_column(Integer, default=0)


class UxCheck(Base):
    """Result of the website checks (crawl, PageSpeed). One row per page and check, replaced on each run."""
    __tablename__ = "ux_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    origin: Mapped[str] = mapped_column(String(10), default="demo")
    path: Mapped[str] = mapped_column(String(300))
    check: Mapped[str] = mapped_column(String(40), index=True)   # catalog.UX_CHECKS key
    severity: Mapped[str] = mapped_column(String(8))             # high | medium | low | ok
    value: Mapped[Optional[float]] = mapped_column(Float)
    detail: Mapped[str] = mapped_column(String(500), default="")


class SyncRun(Base):
    __tablename__ = "sync_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    connector: Mapped[str] = mapped_column(String(20), index=True)
    started: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    finished: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(String(10), default="running")  # running | ok | error
    rows: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(String(600), default="")
    actor: Mapped[str] = mapped_column(String(200), default="schedule")


class Annotation(Base):
    """A dated note shown on the charts (a campaign started, the site changed, tracking was fixed)."""
    __tablename__ = "annotations"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    text: Mapped[str] = mapped_column(String(300))
    created_by: Mapped[str] = mapped_column(String(200))


class Target(Base):
    """A monthly target for one indicator, set by Marketing."""
    __tablename__ = "targets"
    kpi: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[float] = mapped_column(Float)
    updated_by: Mapped[str] = mapped_column(String(200), default="")


class Report(Base):
    """A saved report: the figures it was built from and the text, so it can be reopened and audited."""
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))        # monthly | quarterly | insights
    start: Mapped[date] = mapped_column(Date)
    end: Mapped[date] = mapped_column(Date)
    lang: Mapped[str] = mapped_column(String(2))
    engine: Mapped[str] = mapped_column(String(10))      # rules | claude
    demo: Mapped[bool] = mapped_column(Boolean, default=False)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    created_by: Mapped[str] = mapped_column(String(200))


class ReportSchedule(Base):
    """A report that ePulse builds and e-mails by itself, every week or every month, to chosen ePulse users."""
    __tablename__ = "report_schedules"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    freq: Mapped[str] = mapped_column(String(8))         # weekly | monthly
    day: Mapped[int] = mapped_column(Integer)            # weekly: 0 Monday … 6 Sunday; monthly: day of the month, 1 to 28
    lang: Mapped[str] = mapped_column(String(2), default="el")
    use_ai: Mapped[bool] = mapped_column(Boolean, default=True)
    user_ids: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    sent_end: Mapped[Optional[date]] = mapped_column(Date, nullable=True)   # last day of the latest period that was sent
    status: Mapped[str] = mapped_column(String(16), default="new")  # new | sent | wait_data | wait_daily | wait_mail | no_people | error
    message: Mapped[str] = mapped_column(String(400), default="")
    checked_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    created_by: Mapped[str] = mapped_column(String(200))


FACTS = {"totals": Totals, "traffic": Traffic, "page_stats": PageStat, "event_stats": EventStat, "hour_stats": HourStat,
         "tech_stats": TechStat, "search_stats": SearchStat, "site_search": SiteSearch, "ad_stats": AdStat}
