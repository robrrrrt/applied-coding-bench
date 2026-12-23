from datetime import datetime,timezone
from zoneinfo import ZoneInfo
def to_utc(local_iso,zone,fold):
    return datetime.fromisoformat(local_iso).replace(tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)
