from datetime import date, datetime
from zoneinfo import ZoneInfo

from .config import settings

TZ = ZoneInfo(settings.timezone)


def today() -> date:
    return datetime.now(TZ).date()


def iso(dt) -> str | None:
    return dt.isoformat().replace("+00:00", "Z") if dt else None
