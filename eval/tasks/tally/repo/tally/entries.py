"""Turn input lines into entries."""

from dataclasses import dataclass

from .durations import parse_duration


@dataclass(frozen=True)
class Entry:
    day: str
    project: str
    minutes: int


def parse_line(line):
    """Parse one `DAY PROJECT DURATION` line."""
    day, project, duration = line.split(maxsplit=2)
    return Entry(day, project, parse_duration(duration.strip()))


def read_entries(lines):
    """Parse every entry, skipping blank lines and # comments."""
    entries = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        entries.append(parse_line(line))
    return entries
