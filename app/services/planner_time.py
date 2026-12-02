import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


DEFAULT_ZONE = "Asia/Manila"
MIN_YEAR = 1900
MAX_YEAR = 9998


def zone_for(name=DEFAULT_ZONE):
    try:
        if not name or len(name) > 64 or name.startswith(("posix/", "right/")):
            raise ValueError
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("Use an IANA timezone such as Asia/Manila or America/New_York.") from None


def local_time(utc_value, zone=None):
    utc = utc_value.replace(tzinfo=timezone.utc) if utc_value.tzinfo is None else utc_value
    return utc.astimezone(zone or zone_for())


def _as_utc(local_value):
    return local_value.astimezone(timezone.utc).replace(tzinfo=None)


def utc_midnight(day, zone):
    return _as_utc(datetime.combine(day, time.min, zone))


def parse_date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value or ""):
        raise ValueError("Enter a date in YYYY-MM-DD format.")
    day = date.fromisoformat(value)
    if not MIN_YEAR <= day.year <= MAX_YEAR:
        raise ValueError("Choose a date from 1900 through 9998.")
    return day


def parse_local(value, zone):
    """Reject ambiguous and nonexistent times rather than silently guessing a DST fold."""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2})?", value or ""):
        raise ValueError("Enter a local date and time.")
    parse_date(value[:10])
    naive = datetime.fromisoformat(value)
    possible = {
        utc for fold in (0, 1)
        if (utc := _as_utc(naive.replace(tzinfo=zone, fold=fold)))
        and local_time(utc, zone).replace(tzinfo=None) == naive
    }
    if len(possible) != 1:
        raise ValueError("That local time is ambiguous or skipped by a clock change. Choose another time.")
    return possible.pop()


def duration_label(seconds):
    hours, remaining = divmod(seconds, 3600)
    minutes, seconds = divmod(remaining, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"


def text_field(value, label, limit, *, required=False):
    value = (value or "").strip()
    if required and not value:
        raise ValueError(f"Enter {label.lower()}.")
    if len(value) > limit:
        raise ValueError(f"{label} may contain at most {limit:,} characters.")
    return value


def optional_id(value, *, maximum=2**32 - 1):
    if not value:
        return None
    if not re.fullmatch(r"[0-9]{1,20}", value) or not 1 <= int(value) <= maximum:
        raise ValueError("Choose a valid record.")
    return int(value)


def day_bounds(day, zone):
    return utc_midnight(day, zone), utc_midnight(day + timedelta(days=1), zone)
