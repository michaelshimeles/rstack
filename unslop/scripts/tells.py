#!/usr/bin/env python3
"""Flag the mechanical AI tells from SKILL.md in prose a person will read.

  python3 tells.py PR_BODY.md COMMIT_MSG.txt     # or "-" for stdin
  exit 0 = nothing flagged, 1 = tells found (one per line: path:line: [pattern] text)

It checks the patterns a regex can catch: dashes, curly quotes, emoji, title-case
headings, bold-label bullets, chatbot and filler phrases, listed vocabulary.
Voice, rhythm, specificity, and the rest of SKILL.md stay with the writer.
Code blocks and `inline code` are skipped.
"""

import argparse
import re
import sys

PHRASES = {
    "chatbot phrase (20)": [r"i hope this helps", r"let me know if", r"of course!", r"certainly!", r"great question",
                            r"you'?re absolutely right", r"happy to help", r"feel free to"],
    "filler (23)": [r"in order to", r"due to the fact that", r"it is important to note that", r"it'?s worth noting",
                    r"at the end of the day"],
    "fancy 'is' (8)": [r"serves as", r"stands as", r"\bboasts\b"],
    "AI vocabulary (7)": [r"\bdelve[sd]?\b", r"\bcrucial\b", r"\bpivotal\b", r"\btapestry\b", r"\btestament\b",
                          r"\bunderscores?\b", r"\bshowcas(e|es|ing)\b", r"\bvibrant\b", r"\bintricate\b",
                          r"\binterplay\b", r"\bgarner(s|ed)?\b", r"\bfostering\b", r"\benhances?\b",
                          r"(^|[.!?]\s+)additionally,", r"\bseamless(ly)?\b"],
    "plain word (31)": [r"\butili[sz](e|es|ed|ing)\b", r"\bleverag(e|es|ed|ing)\b", r"\bfacilitat(e|es|ed|ing)\b",
                        r"\bnumerous\b", r"in the event that"],
    "jargon (26)": [r"\bsubstrate\b", r"\bnexus\b", r"\bparadigm\b", r"\bnorth star\b", r"\bflywheel\b",
                    r"\bgold-plating\b"],
    "not just X but Y (9)": [r"\bnot (just|only)\b[^.\n]{0,60}\bbut\b"],
}
COMPILED = [(name, re.compile(pattern, re.I)) for name, patterns in PHRASES.items() for pattern in patterns]
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐✅❌]")
SMALL_WORDS = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to", "via", "vs"}


def title_case(heading):
    words = [w for w in re.findall(r"[A-Za-z][\w'-]*", heading)][1:]
    candidates = [w for w in words if w.lower() not in SMALL_WORDS and not w.isupper()]
    return len(candidates) >= 2 and all(w[0].isupper() for w in candidates)


def scan(text):
    findings, fenced = [], False
    for number, raw in enumerate(text.splitlines(), start=1):
        if re.match(r"^\s*(```|~~~)", raw):
            fenced = not fenced
            continue
        if fenced:
            continue
        line = re.sub(r"`[^`]*`", "", raw)
        line = re.sub(r"https?://\S+", "", line)
        checks = []
        if "—" in line or re.search(r"\s(–|--)\s", line):
            checks.append(("dash (13)", "em dash or dash substitute"))
        if re.search("[“”‘’]", line):
            checks.append(("curly quote (19)", "curly quotes"))
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.*)", line)
        if heading and title_case(heading[1]):
            checks.append(("title case heading (17)", heading[1].strip()))
        if (heading or re.match(r"^\s*([-*+]|\d+\.)\s", line)) and EMOJI.search(line):
            checks.append(("decorative emoji (18)", EMOJI.search(line)[0]))
        if re.match(r"^\s*([-*+]|\d+\.)\s+\*\*[^*]+:\*\*|^\s*([-*+]|\d+\.)\s+\*\*[^*]+\*\*:", line):
            checks.append(("bold-label bullet (16)", line.strip()[:60]))
        for name, pattern in COMPILED:
            match = pattern.search(line)
            if match:
                checks.append((name, match[0].strip()))
        findings.extend((number, name, detail) for name, detail in checks)
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+", help="files to check, or - for stdin")
    args = parser.parse_args(argv)
    found = 0
    for path in args.paths:
        text = sys.stdin.read() if path == "-" else open(path, encoding="utf-8").read()
        for number, name, detail in scan(text):
            print(f"{path}:{number}: [{name}] {detail}")
            found += 1
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
