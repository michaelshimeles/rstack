# tally

Command-line tool that totals time-tracking entries per project.

## Layout

- `tally/durations.py`: parse and format durations.
- `tally/entries.py`: turn input lines into `Entry` records.
- `tally/report.py`: per-project totals and the printed report.
- `tally/cli.py`: argument parsing, file reading, exit codes.
- `tests/`: pytest suite, one file per module.

## Conventions

- User errors print `error: <message>` to stderr and exit with status 2.
- Python 3.10+, standard library only.

## Checks

- `python3 -m pytest -q`
