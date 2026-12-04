#!/usr/bin/env python3
"""plasma_log_timeline.py - chronological timeline of PLASMA: serial markers.

Reads a serial log (default /tmp/opencode/plasma_desktop.log), prints every
line containing a ``PLASMA:`` marker in file order with the elapsed time from
the first marker, plus a summary count per marker name.

Elapsed seconds: if the log line carries a timestamp prefix (e.g. "[ 12.345]"
or "12.345s"), it is used. Raw serial logs captured without timestamps have
no per-line time, so those lines report the relative line offset instead.

Exit status is always 0.
"""

import argparse
import re
import sys

DEFAULT_LOG = "/tmp/opencode/plasma_desktop.log"

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]")
MARKER_RE = re.compile(r"PLASMA:\s*(.*)")
TS_RE = re.compile(r"^\[?\s*(\d+\.\d+)\s*\]?\s*$|^\[?\s*(\d+\.\d+)s?\]?\s")


def clean(raw: str) -> str:
    return ANSI_RE.sub("", raw).replace("\r", "").rstrip("\n")


def extract_ts(line: str):
    """Return (timestamp, remainder) if the line starts with a numeric prefix."""
    m = re.match(r"^\[?\s*(\d+\.\d+)s?\]?\s+(.*)$", line)
    if m:
        return float(m.group(1)), m.group(2)
    return None, line


def main() -> int:
    ap = argparse.ArgumentParser(description="Timeline of PLASMA: markers in a serial log.")
    ap.add_argument("log", nargs="?", default=DEFAULT_LOG, help="serial log path")
    args = ap.parse_args()

    try:
        with open(args.log, "r", encoding="utf-8", errors="replace") as f:
            raw_lines = f.readlines()
    except OSError as e:
        print(f"plasma_log_timeline: cannot read {args.log}: {e}")
        return 0

    events = []  # (lineno, elapsed_or_None, marker_text)
    counts = {}
    t0 = None
    scanned = 0

    for idx, raw in enumerate(raw_lines, 1):
        line = clean(raw)
        scanned += 1
        m = MARKER_RE.search(line)
        if not m:
            continue
        ts, rest = extract_ts(line[: m.start()] + m.group(1))
        if ts is not None and t0 is None:
            t0 = ts
        elapsed = (ts - t0) if (ts is not None and t0 is not None) else None
        marker = m.group(1).strip()
        events.append((idx, elapsed, marker))
        counts[marker] = counts.get(marker, 0) + 1

    print(f"PLASMA timeline: {args.log} ({scanned} lines scanned)")
    if not events:
        print("  no PLASMA: markers found")
        return 0

    print(f"  first marker at line {events[0][0]}")
    for idx, elapsed, marker in events:
        if elapsed is not None:
            when = f"+{elapsed:8.3f}s"
        else:
            when = " line %-6s" % idx
        print(f"  {when}  {marker}")

    print("Summary (count per marker):")
    for marker, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {n:5d}  {marker}")
    print(f"  total: {len(events)} markers, {len(counts)} distinct")
    return 0


if __name__ == "__main__":
    sys.exit(main())
