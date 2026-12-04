"""Command-line entry point: python -m tally FILE."""

import argparse
import sys

from .entries import read_entries
from .report import render


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tally", description="Total time entries per project.")
    parser.add_argument("path", help="file with one `DAY PROJECT DURATION` entry per line")
    args = parser.parse_args(argv)
    try:
        with open(args.path, encoding="utf-8") as handle:
            entries = read_entries(handle)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(render(entries))
    return 0
