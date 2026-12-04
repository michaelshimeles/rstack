Durations with capitals or spaces are counted as zero

My weekly report came out about four hours short. Entries like `2026-03-02 website 1H 30M` or `2026-03-02 website 1h 30m` are silently counted as 0 minutes. So is anything mistyped, like `1x`.

Expected:

- Units are case-insensitive, and whitespace around or between the hours and minutes parts is fine: `1h 30m`, `1H30M`, ` 45m `.
- `parse_duration` raises `ValueError` for text it can't parse instead of returning 0. A valid duration is hours and/or minutes, like `2h`, `45m`, or `1h30m`.
- `python -m tally FILE` reports a bad line instead of counting it: print `error: line N: <reason>` to stderr and exit with status 2, like the existing missing-file error. Lines with a missing field crash with a traceback today; they should get the same treatment.
