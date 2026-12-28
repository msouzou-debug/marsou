"""Master-list settings pages. Rows are deactivated, never deleted. Every change is audited."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from ..auth import current_user, permission_required
from ..extensions import db
from ..workflow.numbering import valid_position_code
from ..services import budget_efinance, cost_centre_sync, efinance_link
from ..services.request_dates import format_datetime
from ..services.request_flash import flash_key
from ..models import ARCHIVE_SITE_CODES, CATEGORIES, ArchiveDeposit, CostCentre, Directorate, Facility, OaySpecialty, Position, audit

bp = Blueprint("settings", __name__, url_prefix="/settings")

PAGES = ("roles", "users", "holidays", "timings", "outbox", "email", "archive")  # pages built in Phase 4, shown on the index

# kind -> model, fields. A field is (name, widget, editable_after_creation, required).
LISTS = {
    "directorate": (Directorate, [("code", "text", False, True), ("name_el", "text", True, True),
                                  ("name_en", "text", True, True), ("has_sci_director", "check", True, False)]),
    "facility": (Facility, [("directorate_id", "directorate", False, True), ("code", "text", False, True),
                            ("name_el", "text", True, True), ("name_en", "text", True, True),
                            ("archive_site_code", "site", True, False)]),
    "position": (Position, [("category", "category", False, True), ("title_el", "text", True, True),
                            ("title_en", "text", True, True), ("code", "poscode", True, False)]),
    "cost_centre": (CostCentre, [("code", "text", False, True), ("name_el", "text", True, True),
                                 ("name_en", "text", True, True), ("directorate_id", "directorate_opt", True, False)]),
    "oay_specialty": (OaySpecialty, [("name", "text", True, True)]),
}
# Label key per column.
LABELS = {
    "code": "settings.col.code", "name_el": "settings.col.name_el", "name_en": "settings.col.name_en",
    "title_el": "settings.col.name_el", "title_en": "settings.col.name_en", "name": "settings.col.name_en",
    "has_sci_director": "settings.has_sci_director", "directorate_id": "field.directorate",
    "category": "field.category", "archive_site_code": "settings.col.archive_site",
}
POSITION_LABEL = "settings.col.position_code"  # a position's `code` is the request-number part, not a unique code


def _spec(kind):
    if kind not in LISTS:
        abort(404)
    return LISTS[kind]


def _values(fields, creating):
    """Read posted values. Returns (values, problem): problem is False, True (a required value is missing) or the
    string key of a message (a value that is not allowed)."""
    values, missing = {}, False
    for name, widget, editable, required in fields:
        if not creating and not editable:
            continue
        if widget == "check":
            values[name] = request.form.get(name) == "1"
            continue
        raw = (request.form.get(name) or "").strip()
        if widget == "directorate":
            raw = int(raw) if raw.isdigit() and db.session.get(Directorate, int(raw)) else None
        elif widget == "directorate_opt":  # optional: blank means no particular Directorate
            if raw and not (raw.isdigit() and db.session.get(Directorate, int(raw))):
                missing = "validation.choose"  # a Directorate that does not exist is never read as "none"
            raw = int(raw) if raw.isdigit() and db.session.get(Directorate, int(raw)) else None
        elif widget == "category" and raw not in CATEGORIES:
            raw = None
        elif widget == "poscode":
            raw = raw.upper() or None
            if raw is not None and not valid_position_code(raw):
                missing = "settings.position_code_invalid"
        elif widget == "site":
            raw = raw.upper() or None
            if raw is not None and raw not in ARCHIVE_SITE_CODES:
                missing = "validation.choose"  # only the twelve codes eArchive knows
        if required and not raw:
            missing = missing or True
        values[name] = raw
    return values, missing


def _snapshot(row, fields):
    return {name: getattr(row, name) for name, *_ in fields} | {"is_active": row.is_active}


PAGE_SIZE = 50  # the cost-centre list only; eFinance's list has about 1,700 rows


def _back(kind):
    """Back to the list, on the same filter and page the form came from."""
    args = {}
    if kind == "cost_centre":
        for name, form_name in (("directorate", "filter_directorate"), ("page", "page")):
            value = (request.form.get(form_name) or "").strip()
            if value:
                args[name] = value
    return redirect(url_for("settings.show", kind=kind, **args))


def _hand_change(kind):
    """A cost centre changed by hand: the next eFinance sync reads the whole list again (no 304), so it can set the
    row back to eFinance's values while the link is on (contract 07)."""
    if kind == "cost_centre":
        cost_centre_sync.forget_etag()


def _efinance_panel():
    """The eFinance panel of the cost-centres page: link state, the budget check's mode and the last sync."""
    last = cost_centre_sync.last_run()
    when = None
    if last and last.get("at"):
        try:
            when = format_datetime(efinance_link.parse_as_of(last["at"]))
        except Exception:
            when = None
    return {"on": efinance_link.is_on(), "last": last, "when": when, "budget": budget_efinance.budget_mode()}


def flash_sync(result):
    """The result of a sync as a flash message (string key and counts)."""
    if result.outcome == "off":
        flash_key("settings.efinance.result.off", "warning")
    elif not result.ok:
        if result.reason in ("safety_stop", "empty"):
            flash_key("settings.efinance.result.safety_stop", "danger")
        else:
            flash_key("settings.efinance.result.failed", "danger", reason=result.reason)
    elif result.outcome == "unchanged":
        flash_key("settings.efinance.result.unchanged", "success")
    else:
        flash_key("settings.efinance.result.changed", "success", **result.counts)
    if result.ok and result.unknown_entities:
        flash_key("settings.efinance.unknown_entities", "warning", codes=", ".join(result.unknown_entities))


@bp.post("/cost_centre/sync")
@permission_required("settings.manage")
def sync_cost_centres():
    """The "Sync now" button: the same code as the nightly `flask sync-cost-centres`."""
    flash_sync(cost_centre_sync.sync(user_id=current_user().id))
    return redirect(url_for("settings.show", kind="cost_centre"))


@bp.get("")
@permission_required("settings.manage")
def index():
    counts = {k: db.session.query(model).count() for k, (model, _f) in LISTS.items()}
    blocked = ArchiveDeposit.query.filter_by(state="blocked").count()  # the alert: deposits waiting for an administrator
    return render_template("settings/index.html", kinds=list(LISTS), counts=counts, pages=PAGES, blocked=blocked)


@bp.get("/<kind>")
@permission_required("settings.manage")
def show(kind):
    model, fields = _spec(kind)
    query = db.session.query(model).order_by(model.id)
    paging = None
    if kind == "cost_centre":
        query = db.session.query(model).order_by(model.code)
        chosen = (request.args.get("directorate") or "").strip()
        if chosen == "none":
            query = query.filter(model.directorate_id.is_(None))
        elif chosen.isdigit():
            query = query.filter(model.directorate_id == int(chosen))
        else:
            chosen = ""
        total = query.count()
        pages = max(1, -(-total // PAGE_SIZE))
        page = request.args.get("page", type=int) or 1
        page = min(max(page, 1), pages)
        rows = query.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).all()
        base = {"directorate": chosen} if chosen else {}
        efinance = _efinance_panel()
        paging = {"page": page, "pages": pages, "total": total, "filter": chosen,
                  "prev_url": url_for("settings.show", kind=kind, page=page - 1, **base) if page > 1 else None,
                  "next_url": url_for("settings.show", kind=kind, page=page + 1, **base) if page < pages else None}
    else:
        rows = query.all()
        efinance = None
    return render_template(
        "settings/list.html", kind=kind, paging=paging, efinance=efinance, position_label=POSITION_LABEL, fields=fields, rows=rows, labels=LABELS, categories=CATEGORIES, site_codes=ARCHIVE_SITE_CODES,
        directorates=Directorate.query.order_by(Directorate.id).all(), kinds=list(LISTS),
    )


@bp.post("/<kind>/add")
@permission_required("settings.manage")
def add(kind):
    model, fields = _spec(kind)
    values, missing = _values(fields, creating=True)
    if missing:
        flash(missing if isinstance(missing, str) else "validation.required", "danger")
        return _back(kind)
    row = model(**values)
    db.session.add(row)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        flash("settings.duplicate_code", "danger")
        return _back(kind)
    audit("list_changed", user_id=current_user().id, object_type=kind, object_id=row.id,
          detail={"action": "add", "after": _snapshot(row, fields)})
    _hand_change(kind)
    db.session.commit()
    flash("settings.saved", "success")
    return _back(kind)


@bp.post("/<kind>/<int:row_id>/edit")
@permission_required("settings.manage")
def edit(kind, row_id):
    model, fields = _spec(kind)
    row = db.session.get(model, row_id) or abort(404)
    values, missing = _values(fields, creating=False)
    if missing:
        flash(missing if isinstance(missing, str) else "validation.required", "danger")
        return _back(kind)
    before = _snapshot(row, fields)
    for k, v in values.items():
        setattr(row, k, v)
    audit("list_changed", user_id=current_user().id, object_type=kind, object_id=row.id,
          detail={"action": "edit", "before": before, "after": _snapshot(row, fields)})
    _hand_change(kind)
    db.session.commit()
    flash("settings.saved", "success")
    return _back(kind)


@bp.post("/<kind>/<int:row_id>/toggle")
@permission_required("settings.manage")
def toggle(kind, row_id):
    model, fields = _spec(kind)
    row = db.session.get(model, row_id) or abort(404)
    row.is_active = not row.is_active
    audit("list_changed", user_id=current_user().id, object_type=kind, object_id=row.id,
          detail={"action": "activate" if row.is_active else "deactivate"})
    _hand_change(kind)
    db.session.commit()
    flash("settings.saved", "success")
    return _back(kind)


from . import archive, holidays, import_page, mail_page, outbox, roles, timings, users  # noqa: E402,F401  Phase 4 pages register on `bp`
