#!/usr/bin/env python3
"""plasma_status.py - compact status table for the PLASMA overnight gate logs.

Reads (read-only):
  /tmp/opencode/overnight_wave4_gate2.log
  /tmp/opencode/plasma_idle_probe_run.log
  /tmp/opencode/plasma_nav_stress_final.log   (authoritative; preferred)
  /tmp/opencode/plasma_nav_stress_run.log     (historical note only)
plus git HEAD / status for the main checkout, kernelhwsrv and
upstream-symbian (via subprocess, read-only).

For nav-stress, the final log is authoritative when present; the old failed
run is shown as a historical note and does not gate the verdict. If the
final log is missing, the old log is used as fallback.

Prints one row per artifact: RESULT line, PASS/FAIL counts; then HEAD and
cleanliness of kernelhwsrv / upstream-symbian; then a final CONSERVATIVE
verdict: PASS only if every listed log has RESULT: PASS. Always exits 0.
"""

import os
import re
import subprocess
import sys

# No byte-identical copy of overnight_wave4_gate2.log survived the
# /tmp/opencode clean. Use the latest workspace-persisted gate log instead;
# per docs/PLASMASHELL_EVIDENCE_INDEX.md wave4_gate2 was superseded by later
# waves, most recently wave 20. Never invent log content.
EVIDENCE = "/home/yuzi/Documents/Sybian REAL/qemu-port/docs/evidence"

LOGS = [
    os.path.join(EVIDENCE, "overnight_wave20_gate.log"),
    "/tmp/opencode/plasma_idle_probe_run.log",
]

NAV_FINAL = "/tmp/opencode/plasma_nav_stress_final.log"
NAV_OLD = "/tmp/opencode/plasma_nav_stress_run.log"

MAIN_REPO = "/home/yuzi/Documents/Sybian REAL"
KERNELHWSRV = os.path.join(MAIN_REPO, "kernelhwsrv")
UPSTREAM_SYMBIAN = os.path.join(
    MAIN_REPO, "upstream-symbian/oss.FCL.interim.SFTools.LinuxBuild"
)

RESULT_RE = re.compile(r"^RESULT:\s*(.*)$", re.MULTILINE)
COUNTS_RE = re.compile(r"(\d+)\s+PASS(?:\S*)\s*,\s*(\d+)\s+FAIL", re.IGNORECASE)


def run_git(repo, *args):
    try:
        proc = subprocess.run(
            ["git", "-C", repo] + list(args),
            capture_output=True,
            text=True,
            timeout=15,
        )
        out = (proc.stdout or "").strip()
        return out if proc.returncode == 0 else out or "error"
    except Exception as exc:  # never let a probe crash the report
        return "error: %s" % exc


def is_clean(repo):
    out = run_git(repo, "status", "--porcelain")
    return out == "", out


def shorten(text, width):
    text = text.strip()
    return text if len(text) <= width else text[: width - 1] + "\u2026"


def analyse_log(path):
    row = {"name": os.path.basename(path), "exists": False}
    try:
        with open(path, "r", errors="replace") as fh:
            data = fh.read()
        row["exists"] = True
    except OSError as exc:
        row["result"] = "missing (%s)" % exc.__class__.__name__
        row["counts"] = "-"
        row["verdict"] = "MISSING"
        return row

    m = RESULT_RE.search(data)
    row["result"] = shorten(m.group(1), 72) if m else "(no RESULT line)"

    cm = COUNTS_RE.search(data)
    row["counts"] = "%s PASS / %s FAIL" % (cm.group(1), cm.group(2)) if cm else "-"

    passed = bool(m) and re.match(r"PASS\b", m.group(1).strip()) is not None
    row["verdict"] = "PASS" if passed else "FAIL"
    return row


def main():
    rows = [analyse_log(p) for p in LOGS]

    # Nav-stress: final log is authoritative when present; old failed log is
    # a historical note only. Fall back to the old log if final is missing.
    nav_final = analyse_log(NAV_FINAL)
    nav_old = analyse_log(NAV_OLD)
    if nav_final["exists"]:
        nav_row = nav_final
        nav_row["name"] = os.path.basename(NAV_FINAL)
    else:
        nav_row = nav_old
    rows.append(nav_row)

    head = run_git(MAIN_REPO, "rev-parse", "--short", "HEAD")
    branch = run_git(MAIN_REPO, "rev-parse", "--abbrev-ref", "HEAD")

    print("PLASMA STATUS")
    print("=" * 100)
    print("%-28s %-6s %-16s %s" % ("artifact", "verdict", "counts", "RESULT"))
    print("-" * 100)
    for r in rows:
        if not r["exists"]:
            print("%-28s %-6s %-16s %s" % (r["name"], r["verdict"], "-", r["result"]))
        else:
            print(
                "%-28s %-6s %-16s %s"
                % (r["name"], r["verdict"], r["counts"], r["result"])
            )
    print("-" * 100)
    if nav_final["exists"] and nav_old["exists"]:
        print(
            "historical: %s (%s) — superseded by %s"
            % (
                nav_old["name"],
                nav_old["verdict"],
                nav_final["name"],
            )
        )
        print("-" * 100)
    print("HEAD: %s (%s)" % (head, branch))
    for label, repo in (
        ("kernelhwsrv", KERNELHWSRV),
        ("upstream-symbian", UPSTREAM_SYMBIAN),
    ):
        clean, dirty = is_clean(repo)
        print("%-28s %s" % (label + " clean:", "yes" if clean else "no (%d dirty)" % len(dirty.splitlines())))

    conservative = all(r["verdict"] == "PASS" for r in rows)
    print("CONSERVATIVE VERDICT: %s" % ("PASS" if conservative else "FAIL"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
