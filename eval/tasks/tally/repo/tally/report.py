"""Per-project totals and the printed report."""

from collections import defaultdict

from .durations import format_minutes


def totals_by_project(entries):
    totals = defaultdict(int)
    for entry in entries:
        totals[entry.project] += entry.minutes
    return dict(sorted(totals.items()))


def render(entries):
    totals = totals_by_project(entries)
    width = max([len("total"), *(len(project) for project in totals)])
    lines = [f"{project.ljust(width)}  {format_minutes(minutes)}" for project, minutes in totals.items()]
    lines.append(f"{'total'.ljust(width)}  {format_minutes(sum(totals.values()))}")
    return "\n".join(lines)
