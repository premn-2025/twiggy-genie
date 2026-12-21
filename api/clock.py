"""The current time, in one place so tests can change it."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now() -> datetime:
    return datetime.now(timezone.utc)


def ist(moment: datetime) -> datetime:
    """For showing to people. Stored times stay in UTC."""
    return moment.astimezone(IST).replace(microsecond=0)
