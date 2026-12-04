#!/usr/bin/env python3
"""Read-only S60 status snapshot. No QEMU, no build, no test, no edits.

All paths are resolved relative to this script, so it works from any cwd.
The GUI/gate verdicts and blocker list are historical records from docs, not
fresh measurements: this command never boots a guest or runs a gate.
"""

import os
import re
import subprocess
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent          # qemu-port/
ROOT = PORT.parent                                     # workspace root
DOCS = PORT / "docs"
S60 = PORT / "s60stage"


def read(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def load_json(path):
    import json
    try:
        return json.loads(read(path))
    except (ValueError, OSError):
        return {}


def head_hash():
    try:
        p = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=10,
        )
        if p.returncode == 0:
            return p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def e32_images():
    d = PORT / "genuine" / "build"
    counts = {}
    try:
        names = os.listdir(d)
    except OSError:
        names = []
    for name in names:
        if (d / name).is_file():
            ext = os.path.splitext(name)[1].lower()
            counts[ext] = counts.get(ext, 0) + 1
    image_exts = (".e32", ".dll", ".exe", ".fsy")
    return sum(counts.get(e, 0) for e in image_exts), sum(counts.values()), counts


def manifest_counts():
    stage = load_json(S60 / "manifest.json")
    volume = load_json(S60 / "volume_manifest.json")
    resources = load_json(PORT / "resources" / "manifest.json")
    graphics = load_json(PORT / "graphics" / "manifest.json")
    n_img = len(stage.get("images", []))
    n_not = len(stage.get("not_staged", []))
    n_vol = len(volume.get("entries", []))
    n_res = len(resources)                       # each key is a resource set
    n_rsc_files = 0
    for v in resources.values():
        if isinstance(v, dict):
            n_rsc_files += sum(1 for k in ("rsc", "rsg") if k in v)
    assets = graphics.get("assets", [])
    n_gfx = len(assets) if isinstance(assets, list) else 0
    return n_img, n_not, n_vol, n_res, n_rsc_files, n_gfx


def gui_verdict():
    text = read(DOCS / "GUI_BOOT_SUCCESS.md")
    m = re.search(r"Verdict:\s*\*{0,2}(PASS|FAIL|BLOCKED)", text)
    verdict = m.group(1) if m else "not recorded"
    c = re.search(r"(\d+)\s*PASS,\s*(\d+)\s*FAIL,\s*(\d+)\s*BLOCKED", text)
    counts = "%s PASS / %s FAIL / %s BLOCKED" % c.groups() if c else "counts not recorded"
    r = re.search(r"exited\s*\*{0,2}(\d+)\*{0,2}", text)
    rc = "rc %s" % r.group(1) if r else "rc not recorded"
    return verdict, counts, rc


def gate_verdict():
    text = read(DOCS / "FINAL_GATE_STATUS.md")
    # Last recorded verdict = the last line carrying a FINALnn_RC token.
    chosen = None
    for line in text.splitlines():
        if re.search(r"FINAL\d+_RC=", line):
            chosen = line
    if not chosen:
        return "not recorded", "unknown"
    m = re.search(r"FINAL(\d+)_RC=(\d+)", chosen)
    tag = "FINAL%s_RC=%s" % (m.group(1), m.group(2)) if m else "RC not parsed"
    v = re.search(r"(?:gate|OVERALL):\s*\*{0,2}(PASS|FAIL)", chosen)
    if not v:
        v = re.search(r"\*{0,2}(PASS|FAIL)\*{0,2}", chosen)
    verdict = v.group(1) if v else ("PASS" if m and m.group(2) == "0" else "FAIL")
    counts = re.search(r"\((\d+ pass, \d+ skip, \d+ fail/not-run)([^)]*)\)", chosen)
    detail = (counts.group(1) + counts.group(2)) if counts else chosen.strip()[:120]
    return verdict, "%s (%s)" % (tag, detail)


def blockers():
    text = read(DOCS / "S60_LAUNCH_BLOCKERS.md")
    headings = re.findall(r"(?m)^##\s+\d+\.\s+(.+)$", text)
    topics = [
        ("15-char key truncation", lambda h: "truncat" in h.lower()),
        ("CENTRALREPOSITORYSRV #UD", lambda h: "centralrepositorysrv" in h.lower() and "#ud" in h.lower()),
        ("FBSERV first-ring-3 frame / shared TSS ESP0", lambda h: "fbserv" in h.lower() and ("chunk" in h.lower() or "panic" in h.lower())),
    ]
    out = []
    for label, match in topics:
        hits = [h.strip() for h in headings if match(h)]
        out.append((label, hits[0] if hits else None, text))
    return out


def main():
    n_stage, n_not, n_vol, n_res, n_rsc, n_gfx = manifest_counts()
    n_images, n_total_files, counts = e32_images()
    ext = " ".join("%s %d" % (e.lstrip("."), counts.get(e, 0))
                   for e in (".e32", ".dll", ".exe", ".fsy"))
    gv, gc, grc = gui_verdict()
    fv, fd = gate_verdict()

    print("S60 STATUS - read-only tree snapshot (no QEMU/build/test; verdicts are historical)")
    print("HEAD: %s (workspace root)" % head_hash())
    print("Genuine E32 images in qemu-port/genuine/build/: %d [%s; %d files total]" %
          (n_images, ext, n_total_files))
    print("Manifests: s60stage %d images (+%d not staged) | volume %d entries | "
          "resources %d sets / %d rsc+rsg files | graphics %d assets" %
          (n_stage, n_not, n_vol, n_res, n_rsc, n_gfx))
    print("[HISTORICAL] GUI boot verdict (GUI_BOOT_SUCCESS.md): %s - %s, %s" % (gv, grc, gc))
    print("[HISTORICAL] Gate verdict (FINAL_GATE_STATUS.md, last recorded): %s - %s" % (fv, fd))
    print("Blockers (S60_LAUNCH_BLOCKERS.md):")
    for label, hit, _text in blockers():
        print("  - %s: %s" % (label, ("recorded - " + hit) if hit else "NOT recorded in current doc"))
    print("NO visible S60 window proven (GUI boot != running phone UI shell)")


if __name__ == "__main__":
    main()
