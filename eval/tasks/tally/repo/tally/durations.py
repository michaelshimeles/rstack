"""Parse and format durations written like 1h30m."""

import re

# TODO: support a "d" unit for days once the billing team agrees on 8h or 24h.
_PATTERN = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?$")


def parse_duration(text):
    """Return the number of minutes in a duration such as 1h30m, 2h or 45m."""
    match = _PATTERN.match(text)
    if not match:
        return 0
    hours, minutes = match.groups()
    return int(hours or 0) * 60 + int(minutes or 0)


def format_minutes(total):
    """Format minutes as 1h05m."""
    hours, minutes = divmod(total, 60)
    return f"{hours}h{minutes:02d}m"
