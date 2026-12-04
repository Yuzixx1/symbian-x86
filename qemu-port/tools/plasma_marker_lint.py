#!/usr/bin/env python3
"""plasma_marker_lint.py -- verify PLASMA serial markers in plasma_shell.cpp.

Checks that genuine/desktop/src/plasma_shell.cpp still emits the exact
marker strings consumed by tools/r1_plasma_desktop_test.py and
tools/r1_plasma_idle_probe.py:

  * the five original required markers (asset file loaded, status pane
    drawn, S60 menu grid drawn, softkey bar drawn, phone UI on framebuffer),
  * submenu opened / submenu closed,
  * screen main / screen idle,
  * idle focus.

Each marker is reported PASS/FAIL with the source line number; the exit
code is 1 if any marker is missing.

--check-harness additionally greps the two harnesses for the same strings
and reports mismatches (a marker required by this lint but absent from a
harness, or a PLASMA marker literal in a harness this lint does not know).
"""

import argparse
import re
import sys
from pathlib import Path

PORT_DIR = Path(__file__).resolve().parent.parent
SOURCE = PORT_DIR / "genuine" / "desktop" / "src" / "plasma_shell.cpp"
DESKTOP_TEST = PORT_DIR / "tools" / "r1_plasma_desktop_test.py"
IDLE_PROBE = PORT_DIR / "tools" / "r1_plasma_idle_probe.py"

# Marker -> (description, which harnesses use it: D=desktop test, I=idle probe)
REQUIRED_MARKERS = (
    ("PLASMA: asset file loaded", "five original required (desktop test)", "D"),
    ("PLASMA: status pane drawn", "five original required (desktop test)", "D"),
    ("PLASMA: S60 menu grid drawn", "five original required (desktop test)", "D"),
    ("PLASMA: softkey bar drawn", "five original required (desktop test)", "D"),
    ("PLASMA: phone UI on framebuffer", "five original required (desktop test)", "D"),
    ("PLASMA: submenu opened", "submenu phase (desktop test)", "D"),
    ("PLASMA: submenu closed", "submenu phase (desktop test)", "D"),
    ("PLASMA: screen main", "idle probe enter/leave + desktop test", "DI"),
    ("PLASMA: screen idle", "idle probe F1 transition", "I"),
    # Emitted by the shell (idle focus reporting) but not waited on
    # literally by either harness -- checked in the source only.
    ("PLASMA: idle focus", "source-only (no harness waits on it)", ""),
    # Message-detail phase (source-only): no harness waits on these yet.
    ("PLASMA: message detail drawn", "source-only (no harness waits on it)", ""),
    ("PLASMA: message detail closed", "source-only (no harness waits on it)", ""),
    # Options popup phase; "options action" is a prefix match (the shell
    # appends the action name). Not waited on literally by either harness.
    ("PLASMA: options opened", "options popup (source-only)", ""),
    ("PLASMA: options closed", "options popup (source-only)", ""),
    ("PLASMA: options action", "options popup, prefix match (source-only)", ""),
)


def normalize_concat(text):
    """Join C string literals split across lines ("..." newline "...")."""
    return re.sub(r'"\s*\n\s*"', "", text)


def find_marker(text, normalized, needle):
    """Return (line_number, source_variant) or (None, None).

    Tries the raw text first, then the concatenation-joined text (markers
    may be emitted as two adjacent literals across a line break).
    """
    idx = text.find(needle)
    if idx >= 0:
        return text.count("\n", 0, idx) + 1, "raw"
    idx = normalized.find(needle)
    if idx >= 0:
        return normalized.count("\n", 0, idx) + 1, "joined"
    return None, None


def lint_source():
    if not SOURCE.is_file():
        print(f"FAIL source not found: {SOURCE}")
        return False
    text = SOURCE.read_text(encoding="utf-8", errors="replace")
    normalized = normalize_concat(text)
    ok = True
    print(f"source : {SOURCE}")
    for needle, desc, _ in REQUIRED_MARKERS:
        line, variant = find_marker(text, normalized, needle)
        if line is None:
            print(f"  FAIL  {needle!r}  ({desc}) -- not found")
            ok = False
        else:
            tag = "" if variant == "raw" else f"  [{variant} literals]"
            print(f"  PASS  {needle!r}  line {line}{tag}")
    return ok


def lint_harness(path, flags, name):
    print(f"harness: {path}")
    if not path.is_file():
        print(f"  FAIL  harness not found: {path}")
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    ok = True
    for needle, desc, needs in REQUIRED_MARKERS:
        if name not in needs:
            continue
        if needle not in text:
            print(f"  MISMATCH  {needle!r} expected in {name} ({desc}), not found")
            ok = False
    # Any PLASMA: literal in the harness the lint does not require?
    known = {needle for needle, _, _ in REQUIRED_MARKERS}
    for m in re.finditer(r'"(PLASMA: [^"]*)"', text):
        lit = m.group(1)
        # harness literals may carry byte-prefix or suffix formatting
        if not any(lit.startswith(k) or k in lit for k in known):
            print(f"  NOTE  unknown PLASMA literal at line "
                  f"{text.count(chr(10), 0, m.start()) + 1}: {lit!r}")
    return ok


def main():
    ap = argparse.ArgumentParser(
        description="Verify PLASMA serial markers in plasma_shell.cpp "
                    "(and optionally in the r1 plasma harnesses).")
    ap.add_argument("--check-harness", action="store_true",
                    help="also grep the harnesses for the same strings and "
                         "report mismatches")
    args = ap.parse_args()

    ok = lint_source()
    if args.check_harness:
        print()
        ok &= lint_harness(DESKTOP_TEST, None, "D")
        ok &= lint_harness(IDLE_PROBE, None, "I")

    print()
    if ok:
        print("RESULT: PASS -- all required PLASMA markers present"
              + (" and harnesses consistent" if args.check_harness else ""))
        return 0
    print("RESULT: FAIL -- missing markers (see above)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
