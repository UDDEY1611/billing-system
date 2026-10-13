from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LOCAL_TIMEZONE = ZoneInfo('Asia/Kolkata')


def to_local_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(LOCAL_TIMEZONE)


def format_local_datetime(value: datetime | None, fmt: str = '%d %b %Y, %I:%M %p') -> str:
    if value is None:
        return ''
    local_value = to_local_datetime(value)
    return local_value.strftime(fmt)
