#!/usr/bin/env python3
"""Plasma claim check: grep PLASMASHELL_*.md docs for known stale phrases.

Scans qemu-port/docs/PLASMASHELL_*.md (relative to this script's repo
layout) for phrases that indicate stale or overreaching claims, prints
file:line hits, and exits 1 if any are found, 0 if clean.
"""

import argparse
import re
import sys
from pathlib import Path

# Stale phrases to reject, as case-insensitive regexes. Each entry is
# (label, pattern). Patterns are matched per line.
STALE_PATTERNS = [
    ("not handled", r"not\s+handled"),
    ("clock-only", r"clock[\s-]*only"),
    ("tone-shaping not applied", r"tone[\s-]*shaping\s+not\s+applied"),
    ("skin overlay used", r"skin\s+overlay\s+used"),
    ("F5-select", r"F5[\s-]*select"),
]

DEFAULT_DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
DOCS_GLOB = "PLASMASHELL_*.md"

# Docs excluded from scanning. These documents exist to enumerate stale
# claims (audit results, honest-claims lists), so quoting the patterns is
# their purpose, not a violation. Match on a substring of the doc filename.
EXCLUDED_DOC_NAME_SUBSTRINGS = ("CLAIM",)


def is_excluded(path: Path) -> bool:
    name = path.name.upper()
    return any(substr in name for substr in EXCLUDED_DOC_NAME_SUBSTRINGS)


def scan_file(path: Path):
    """Yield (line_number, label, line_text) for each stale-phrase hit."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        return
    for lineno, line in enumerate(text.splitlines(), start=1):
        for label, pattern in STALE_PATTERNS:
            if re.search(pattern, line, flags=re.IGNORECASE):
                yield lineno, label, line.rstrip()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Check PLASMASHELL_*.md docs for stale phrases."
    )
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=DEFAULT_DOCS_DIR,
        help=f"Directory containing {DOCS_GLOB} files "
        f"(default: {DEFAULT_DOCS_DIR})",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress per-hit output; only the exit code signals the result.",
    )
    args = parser.parse_args(argv)

    docs_dir: Path = args.docs_dir
    if not docs_dir.is_dir():
        print(f"error: docs directory not found: {docs_dir}", file=sys.stderr)
        return 2

    files = sorted(p for p in docs_dir.glob(DOCS_GLOB) if not is_excluded(p))
    skipped = sorted(p for p in docs_dir.glob(DOCS_GLOB) if is_excluded(p))
    if not files:
        print(f"error: no {DOCS_GLOB} files in {docs_dir}", file=sys.stderr)
        return 2
    if skipped and not args.quiet:
        for path in skipped:
            print(f"skipped (excluded stale-claims listing doc): {path}")

    hit_count = 0
    for path in files:
        for lineno, label, line_text in scan_file(path):
            hit_count += 1
            if not args.quiet:
                print(f"{path}:{lineno}: [{label}] {line_text.strip()}")

    if hit_count:
        print(f"\n{hit_count} stale phrase hit(s) in {len(files)} file(s) scanned.")
        return 1

    print(f"clean: no stale phrases in {len(files)} file(s) scanned.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
