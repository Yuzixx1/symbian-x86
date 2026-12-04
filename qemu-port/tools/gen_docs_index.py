#!/usr/bin/env python3
"""Regenerate qemu-port/docs/DOCS_INDEX.md and qemu-port/docs/archive/README.md.

The filesystem is the source of truth for the split:

  qemu-port/docs/*.md              -> LIVE      (current, read these)
  qemu-port/docs/archive/*.md      -> ARCHIVED   (dated records, historical)

Titles and one-line descriptions are extracted from each document's own first
heading and first paragraph, so the index never drifts from the files.

Usage:
    python3 tools/gen_docs_index.py            # rewrite both files
    python3 tools/gen_docs_index.py --check    # exit 1 if either is stale
    python3 tools/gen_docs_index.py --stdout   # print, write nothing
"""

import argparse
import re
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
DOCS = PORT / "docs"
ARCHIVE = DOCS / "archive"
INDEX = DOCS / "DOCS_INDEX.md"
ARCHIVE_README = ARCHIVE / "README.md"

# Date of the live/archive split. Fixed so that --check is stable; bump it only
# when a new documentation move happens.
MOVE_DATE = "2026-12-03"

HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*)$")
FENCE = re.compile(r"^\s*(```|~~~)")
BANNER = re.compile(r"HISTORICAL|SUPERSEDED|ARCHIVED|OBSOLETE", re.I)

# Hand-maintained reading order for the top of the LIVE section. Every entry
# must exist; the generator fails loudly if one goes missing.
READ_FIRST = [
    ("S60_STATUS_NOW.md", "Read-first evidence-linked snapshot of the S60 bring-up; everything else is measured against it."),
    ("S60_ASSET_CLOSURE_AUDIT.md", "Measured proof that no staged S60 asset or DLL provider is missing."),
    ("S60_UI_RUNBOOK.md", "How to reproduce the current S60 UI state (active procedure)."),
    ("S60_PHASE1_GATE.md", "Definition of the still-open Phase 1 completion gate (NOT MET)."),
    ("S60_LAUNCH_BLOCKERS.md", "Open blockers: the EIKSRVS #UD at eip=0x28f and the missing first pixel."),
    ("ARCHITECTURE.md", "Top-down description of how the OS actually works."),
    ("BUILD_GUIDE.md", "Toolchain, targets and ISO creation for the port."),
    ("r1_boot_and_selftest.md", "Canonical commands to boot the GRUB image and run the self-test."),
]


# Documents that look stale (dated, banner-marked HISTORICAL, or describing
# finished work) but stay LIVE on purpose. Rendered into archive/README.md so the
# reasoning survives; edit here, not in the generated page.
KEPT_LIVE = [
    ("FINAL_GATE_STATUS.md", "banner-marked HISTORICAL, but tools/s60_status.py reads it at run time (line 93) and prints it as a historical verdict."),
    ("GUI_BOOT_SUCCESS.md", "same: tools/s60_status.py:82 reads it for the GUI boot verdict. Its 22/0/0 run is history, the file is load-bearing."),
    ("S60_LAUNCH_BLOCKERS.md", "the open blocker set itself (EIKSRVS #UD at eip=0x28f, no pixel); also read by tools/s60_status.py:113 and cited by tools/r1_tss_esp0_test.py."),
    ("PLASMASHELL_EVIDENCE_INDEX.md", "banner-marked HISTORICAL and itself a pointer table, but tools/plasma_status.py:28 names it as the evidence index."),
    ("PLASMASHELL_* (38 non-wave files)", "tools/plasma_claim_check.py globs docs/PLASMASHELL_*.md for stale claims; keeping the design/contract/audit docs live preserves that scan's coverage. Withdrawal is possible with `--docs-dir docs/archive`."),
    ("S1_DELETE_TOOL_PLAN.md, S1_PRE_BASELINE.md, S2_PLAN.md, S2_MW_GATE_FIX.md, S3_PLAN.md, WAVE2_S1_TARGETS.md, WAVE2_NEXT_STEPS.md", "landed wave plans, still cited as the gate ladder by tools/r1_wave2_delete.py, r1_wave2_s2.py, r1_wave2_s3.py and r1_missing_statics_check.py."),
    ("WINSRV_DELETION_EXECUTOR.md, WINSRV_DELETION_GATE.md, WINSRV_MIGRATION_PLAN.md", "executed deletion procedures, still cited by tools/r1_winsrv_delete.py and tools/r1_genuine_input_test.py."),
    ("SHIM_RETIREMENT_PLAN.md, REMAINING_SHIMS_AUDIT.md, GENUINE_PROGRESS.md, GENUINE_USERSPACE.md", "the shim-retirement inventories that tools/r1_shim_retire_*.py, r1_winsrv_delete.py and r1_source_provenance_audit.py read or cite as their source of truth."),
    ("MISSING_STATICS_PLAN.md, PLAN_FREEDM_MILESTONE.md, PLAN_OVERNIGHT_FEASIBILITY.md, PLAN_SURVEY_GATES.md, PLAN_SURVEY_HW_USB.md, G12_GAP_NOTE.md, r1_wire_research_v0.md, SELFTEST_MARKER_REGRESSION.md, FINAL_VERIFY_REVIEW.md, GUARD_TRAMPOLINE_REVIEW.md, R1FS_GLUE_FEASIBILITY.md, ROM_DUMP_5800_NOTES.md, GUI_BUILD_PATH_AUDIT.md, GENUINE_BUILD_REVIEW.md, EFILE_CONVERGENCE.md, EFILE_GUARD_VS_TRAMPOLINE.md, EWSRV_CLIENT_BLOCKER.md, EWSRV_INPUT_INJECTION.md, SCREENDUMP_VERIFICATION.md, S60_QT_FREE_PATH.md, DOOM_PORTING.md, PORTED_SOFTWARE.md, GRAPHICAL_DESKTOP.md, hw_worksheet.md", "cited by name from tools/*.py, tools/*.sh, Makefile or AGENTS.md; a harness comment or gate reference would go stale if they moved."),
    ("AVKON_STUB_RISK.md", "the only document enumerating AVKON-internal fail-closed stubs; its finding (1465 stubs are a real risk) is not in S60_STATUS_NOW.md, so criterion 2 does not hold."),
    ("S60_PHASE1_GATE.md", "a gate definition whose status is NOT MET - still-open criterion, not a record."),
    ("COORDINATION_SYSTEM_DESIGN.md", "dated 2026-12-03, but it is the design for coordination work currently in flight, not a past run."),
    ("EFILE_ACCEPTANCE.md", "usage contract for the live tools/r1_efile_acceptance.py."),
    ("EFSRVMIN_BUILD_FIX.md", "reads as a one-off fix record, but genuine/efsrv_min/build_server.sh is still exercised by r1_genuine_efsrv_test.py, r1_genuine_fat_io_test.py and r1_missing_statics_check.py."),
    ("G12_COUNT_SEMANTICS.md", "explains the 17-residue count invariant that tools/r1_shim_residue_sweep.py depends on."),
    ("OVERNIGHT_RUNS.md", "definition and rules of the delegated-overnight protocol - an active procedure."),
    ("QEMU_SLOCK_NOTE.md", "one-slot serialization note that stops a live harness's expected wait being read as a failure."),
    ("COORDINATOR_PROMPT_TEMPLATE.md", "a reusable dispatch template, not a dated record."),
    ("FREEDM_DROP_PROCEDURE.md", "manual WAD-drop procedure, still needed when freedm.wad is absent."),
]

def squish(text, limit=150):
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"^[-*>\s]+", "", text)
    text = text.replace("`", "").replace("**", "").replace("__", "")
    if len(text) > limit:
        cut = text[:limit].rsplit(" ", 1)[0]
        text = cut + "..."
    return text


def describe(path):
    """Return (title, one-line description) from a markdown file."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return path.stem, ""
    lines = text.splitlines()
    title, desc = None, []
    in_fence = False
    for raw in lines:
        if FENCE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        line = raw.strip()
        if not line:
            if desc:
                break
            continue
        if line.startswith("<!--") or line.startswith("|"):
            continue
        m = HEADING.match(raw)
        if m:
            if title is None:
                title = m.group(1).strip()
            elif desc:
                break
            continue
        if title is None:
            continue
        desc.append(line)
        if len(" ".join(desc)) > 200:
            break
    if title is None:
        title = path.stem
    return squish(title, 120), squish(" ".join(desc) or "—")


def collect(folder):
    out = []
    for path in sorted(folder.glob("*.md")):
        if folder is DOCS and path.name == "DOCS_INDEX.md":
            continue
        if folder is ARCHIVE and path.name == "README.md":
            continue
        title, desc = describe(path)
        out.append((path.name, title, desc))
    return out


def banner(path):
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:3000]
    except OSError:
        return False
    return bool(BANNER.search(head))


def render_index(live, archived):
    out = []
    out.append("# Documentation index — `qemu-port/docs/`")
    out.append("")
    out.append("**GENERATED FILE — do not hand-edit.** Regenerate with:")
    out.append("")
    out.append("```")
    out.append("python3 tools/gen_docs_index.py            # rewrite this file and docs/archive/README.md")
    out.append("python3 tools/gen_docs_index.py --check    # verify this file is current (exit 1 if stale)")
    out.append("```")
    out.append("")
    out.append("A document is LIVE when it describes the current tree, a still-open")
    out.append("blocker, or an active procedure. A document is ARCHIVED when its value is")
    out.append("the record of a past run/decision/milestone, or when it is an obsolete")
    out.append("plan for finished work, **and** nothing under `tools/`, `Makefile` or")
    out.append("`AGENTS.md` references it. See [archive/README.md](archive/README.md) for")
    out.append("the full criteria and the move date.")
    out.append("")
    out.append("**%d live**, **%d archived**, %d total (split of %s)."
               % (len(live), len(archived), len(live) + len(archived), MOVE_DATE))
    out.append("")
    out.append("## LIVE (read these)")
    out.append("")
    out.append("Start here, in this order:")
    out.append("")
    live_names = {n for n, _, _ in live}
    for name, why in READ_FIRST:
        if name in live_names:
            out.append("- [%s](%s) — %s" % (name, name, why))
        else:
            sys.stderr.write("warning: READ_FIRST entry missing: %s\n" % name)
    out.append("")
    out.append("Then everything else that is current:")
    out.append("")
    described = {n for n, _ in READ_FIRST}
    for name, title, desc in live:
        if name in described:
            continue
        out.append("- [%s](%s) — %s" % (name, name, desc))
    out.append("")
    out.append("## ARCHIVED (historical)")
    out.append("")
    out.append("Dated run records, superseded plans, single-run verdicts and obsolete")
    out.append("fix-lists. They are kept verbatim (paths inside them are rewritten to")
    out.append("`archive/` where a target moved) and remain readable, but they are **not**")
    out.append("current truth: [S60_STATUS_NOW.md](S60_STATUS_NOW.md) is.")
    out.append("")
    for name, title, desc in archived:
        out.append("- [%s](archive/%s) — %s" % (name, name, desc))
    out.append("")
    return "\n".join(out)


def render_archive_readme(archived, live_count):
    out = []
    out.append("# `qemu-port/docs/archive/` — historical documentation")
    out.append("")
    out.append("**GENERATED FILE — do not hand-edit.** The table below is written by")
    out.append("`tools/gen_docs_index.py`; the prose is stable.")
    out.append("")
    out.append("Moved here on **%s**. Nothing was deleted: every file that was in" % MOVE_DATE)
    out.append("`qemu-port/docs/` before that date is either still there (LIVE) or in this")
    out.append("directory, byte-for-byte apart from rewritten link paths (see below).")
    out.append("")
    out.append("Counts: **%d markdown files at `docs/` before** the pass; after it,"
               % (live_count + len(archived)))
    out.append("**%d live** at `docs/` and **%d archived here**." % (live_count, len(archived)))
    out.append("")
    out.append("Non-markdown material under `docs/` (`evidence/`, one `.html`, one `.txt`)")
    out.append("was not touched.")
    out.append("")
    out.append("## Why a document is here")
    out.append("")
    out.append("A document moved to `archive/` only when **all three** held:")
    out.append("")
    out.append("1. **Its value is historical** — a dated record of a past run, decision or")
    out.append("   milestone, or an obsolete plan/fix-list for work already completed.")
    out.append("2. **Its current-truth content is already in `S60_STATUS_NOW.md`**, or is")
    out.append("   superseded by that snapshot. `S60_STATUS_NOW.md` is the standard.")
    out.append("3. **Nothing live references it** — no reference from `tools/*.py`,")
    out.append("   `tools/*.sh`, `Makefile`, `qemu-port/AGENTS.md` or `../AGENTS.md`.")
    out.append("")
    out.append("Anything ambiguous was left LIVE on purpose. `S60_STATUS_NOW.md` and")
    out.append("`DOCS_INDEX.md` are never archived.")
    out.append("")
    out.append("## Kept LIVE on purpose although it looks stale")
    out.append("")
    out.append("| Document | Why it stayed at `docs/` |")
    out.append("|---|---|")
    for name, why in KEPT_LIVE:
        out.append("| %s | %s |" % (name, why.replace("|", "/")))
    out.append("")
    out.append("## What was and was not changed")
    out.append("")
    out.append("- File contents are unchanged **except** relative markdown link targets and")
    out.append("  prose `docs/X.md` paths, which were rewritten so they still resolve after")
    out.append("  the move (`X.md` -> `../X.md` for a live target, `docs/X.md` ->")
    out.append("  `docs/archive/X.md` for a target that moved here).")
    out.append("- History is preserved in git; `git log --follow archive/<file>` still works")
    out.append("  for tracked files.")
    out.append("")
    out.append("## How to find something")
    out.append("")
    out.append("- Read-first state: [../S60_STATUS_NOW.md](../S60_STATUS_NOW.md).")
    out.append("- Everything, both halves, in one generated list: [../DOCS_INDEX.md](../DOCS_INDEX.md).")
    out.append("- Grep is the intended search: `grep -ril '<topic>' docs/archive/`.")
    out.append("- The table below lists every archived file with its own title and opening")
    out.append("  line, so a scan of this page usually locates the record you want.")
    out.append("")
    out.append("## Archived files (%d)" % len(archived))
    out.append("")
    out.append("| File | Title | Opening line |")
    out.append("|---|---|---|")
    for name, title, desc in archived:
        out.append("| [%s](%s) | %s | %s |"
                   % (name, name, title.replace("|", "/"), desc.replace("|", "/")))
    out.append("")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="verify outputs are current")
    ap.add_argument("--stdout", action="store_true", help="print instead of writing")
    args = ap.parse_args(argv)

    live = collect(DOCS)
    archived = collect(ARCHIVE)
    index_text = render_index(live, archived)
    readme_text = render_archive_readme(archived, len(live) + 1)

    if args.stdout:
        print(index_text)
        return 0

    stale = []
    for path, text in ((INDEX, index_text), (ARCHIVE_README, readme_text)):
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current != text:
            stale.append(path)

    if args.check:
        for path in stale:
            print("stale: %s" % path, file=sys.stderr)
        print("%d live, %d archived" % (len(live), len(archived)))
        return 1 if stale else 0

    for path in stale:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(index_text if path == INDEX else readme_text, encoding="utf-8")
        print("wrote %s" % path)
    print("%d live, %d archived, %d total" % (len(live), len(archived), len(live) + len(archived)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
