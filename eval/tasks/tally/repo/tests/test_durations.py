from tally.durations import format_minutes, parse_duration


def test_parses_hours_and_minutes():
    assert parse_duration("1h30m") == 90


def test_parses_hours_only():
    assert parse_duration("2h") == 120


def test_parses_minutes_only():
    assert parse_duration("45m") == 45


def test_formats_minutes():
    assert format_minutes(90) == "1h30m"
    assert format_minutes(5) == "0h05m"
