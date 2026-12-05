from django.utils.dateparse import parse_datetime
from django.utils.timezone import is_aware


def event_date(value):
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        parsed = parse_datetime(value)
    except ValueError:
        return None
    return parsed if parsed is not None and is_aware(parsed) else None


def valid_capacity(value):
    return type(value) is int and 1 <= value <= 100_000
