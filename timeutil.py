from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Fortaleza")


def local_now() -> datetime:
    return datetime.now(TZ)


def local_today():
    return local_now().date()
