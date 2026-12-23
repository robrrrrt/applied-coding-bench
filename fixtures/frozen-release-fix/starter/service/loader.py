from service.durations import parse_duration
from service.retry import delays


def load(settings):
    return {"timeout": parse_duration(settings.get("timeout", "30s")), "delays": delays(settings.get("retries", 3))}
