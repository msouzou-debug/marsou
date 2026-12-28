"""Background service (brief section 6). Run it next to the web app:  python -m app.worker

Every minute it converts newly uploaded files and sends the 24-hour reminder for posts that
are due and still not approved (brief 4.3). Scheduled publishing and statistics sync join it in v2.
"""
import logging
import time
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import adspend, archive, audit, boardnote, convert, inbox, keydays, mailer, runtime, spokes
from .common import TZ
from .config import settings
from .db import SessionLocal, now
from .common import today
from .models import Post, ReportSchedule, User, UserRole

log = logging.getLogger("esocial.worker")


def send_reminders(db: Session) -> int:
    """One reminder per post version: to every approver who may approve it, with a copy to the owner."""
    due = db.scalars(select(Post).where(Post.status == "review", Post.scheduled_at.is_not(None),
                                        Post.scheduled_at <= now() + timedelta(hours=24))).unique().all()
    sent = 0
    for p in due:
        if p.reminded_version == p.version:
            continue
        approvers = db.scalars(select(User).join(UserRole).where(UserRole.role == "approver", User.active,
                                                                 User.id.not_in([p.owner_id, p.submitted_by or 0]))).unique().all()
        when = p.scheduled_at.astimezone(TZ).strftime("%d/%m/%Y %H:%M")
        late = p.scheduled_at < now()
        subject = (f"eSocial: η ανάρτηση #{p.id} δεν έχει εγκριθεί και η ώρα της πέρασε / post #{p.id} is past its time and not approved" if late
                   else f"eSocial: η ανάρτηση #{p.id} βγαίνει σε λιγότερο από 24 ώρες και δεν έχει εγκριθεί / post #{p.id} is due within 24 hours and not approved")
        body = f"{when}\n{p.owner.name}\n\n{p.text_el[:500]}\n\n{settings.public_url}/#/compose/{p.id}"
        for u in approvers:
            mailer.send(db, u.email, subject, body)
        mailer.send(db, p.owner.email, subject, body)
        p.reminded_version = p.version
        audit.log(db, None, "post.reminder", "post", p.id, None, {"version": p.version, "approvers": len(approvers)}, actor="eSocial")
        sent += 1
    db.commit()
    return sent


def send_reports(db: Session, on=None) -> int:
    """Each schedule goes out once per period: weekly reports from Monday, monthly ones from the 1st."""
    from .routers.stats import due_period, send_schedule

    on, sent = on or today(), 0
    for sc in db.scalars(select(ReportSchedule).where(ReportSchedule.active)).all():
        if sc.last_period_end != due_period(sc.frequency, on)[1]:
            try:
                send_schedule(db, sc, on)
                sent += 1
            except Exception:
                log.exception("report schedule %s failed", sc.id)
            db.commit()
    return sent


_ticks = {"n": 0, "purged": None, "ads": None}


def collect_ads(db: Session) -> None:
    """Spend from the Meta ad account once a day, when switched on."""
    if not settings.meta_ads or _ticks["ads"] == today():
        return
    _ticks["ads"] = today()
    try:
        adspend.collect_meta(db)
        db.commit()
    except Exception:
        db.rollback()
        log.exception("ad spend collection failed")


def collect_inbox(db: Session) -> None:
    """Comments and mentions from Meta every 5 minutes (when switched on), news feeds every hour, clean-up once a day."""
    n = _ticks["n"]
    _ticks["n"] = n + 1
    feeds, meta = n % 60 == 0, n % 5 == 0 and settings.meta_collect
    try:
        if feeds or meta:
            inbox.collect(db, feeds=feeds, meta=meta)
        inbox.rate(db)
        spokes.rate(db)
        keydays.send(db)
        inbox.send_alerts(db)
        inbox.send_brief(db)
        spokes.send_weekly(db)
        boardnote.auto(db)
        if _ticks["purged"] != today():
            inbox.purge(db)
            spokes.purge(db)
            _ticks["purged"] = today()
        db.commit()
    except Exception:
        db.rollback()
        log.exception("inbox collection failed")


def tick() -> None:
    with SessionLocal() as db:
        runtime.refresh(db, force=True)  # settings saved on the Settings screen
        collect_inbox(db)
        collect_ads(db)
        n = convert.run_pending(db)
        r = send_reminders(db)
        e = send_reports(db)
        archive.queue_audit_month(db)
        db.commit()
        archive.send_pending(db)
        if n or r or e:
            log.info("converted %s file(s), sent %s reminder(s), %s scheduled report(s)", n, r, e)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    log.info("worker started")
    while True:
        try:
            tick()
        except Exception:
            log.exception("worker tick failed")  # e.g. database restart: try again next minute
        time.sleep(60)


if __name__ == "__main__":
    main()
