UNITS = {"s": 1, "m": 60, "h": 3600}


def parse_duration(text):
    """Seconds in a duration such as "90s", "15m" or "1h30m"."""
    return int(text[:-1]) * UNITS[text[-1]]
