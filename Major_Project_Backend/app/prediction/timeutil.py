from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    return datetime.now(IST)


def to_ist(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=IST)
    return value.astimezone(IST)


def day_bounds(value: datetime) -> tuple[datetime, datetime]:
    local = to_ist(value)
    start = datetime.combine(local.date(), time.min, tzinfo=IST)
    return start, start + timedelta(days=1)
