#!/usr/bin/env python3
"""r1_genuine_graphics_test.py -- verify the staged genuine S60 graphics.

Checks every asset declared in qemu-port/graphics/manifest.json:

  1. the upstream source file exists under upstream-symbian/ and its
     SHA-256 still matches the hash pinned in the manifest;
  2. the upstream source is tracked by its own git repository (proves the
     asset is genuine upstream content, not a local stray file);
  3. the staged output exists under qemu-port/graphics/gen/, is non-empty,
     is a valid PNG (magic + parseable IHDR), and its pixel dimensions
     match both the manifest and the render rule (viewBox scale);
  4. the staged output's SHA-256 matches the manifest;
  5. re-rendering the source through generate_from_upstream.py
     --verify-only reproduces the staged bytes byte-for-byte
     (determinism / freshness), when cairosvg is available;
  6. no stray unmanaged file sits in gen/ and every output has a role.

Exit code 0 = all checks pass.  Standard library only (cairosvg optional).

Usage: python3 tools/r1_genuine_graphics_test.py [-v]
"""
import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
QEMU_PORT = os.path.dirname(SCRIPT_DIR)
ROOT = os.path.dirname(QEMU_PORT)
GRAPHICS = os.path.join(QEMU_PORT, "graphics")
GEN_DIR = os.path.join(GRAPHICS, "gen")
MANIFEST = os.path.join(GRAPHICS, "manifest.json")
UPSTREAM = os.path.join(ROOT, "upstream-symbian")

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

_failures = []
_checks = 0


def check(cond, msg):
    global _checks
    _checks += 1
    if not cond:
        _failures.append(msg)
    return cond


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def parse_png(data):
    """Return (width, height) from the IHDR, or raise ValueError."""
    if not data.startswith(PNG_MAGIC):
        raise ValueError("not a PNG")
    if len(data) < 33:
        raise ValueError("truncated PNG")
    length, ctype = struct.unpack(">I4s", data[8:16])
    if ctype != b"IHDR" or length != 13:
        raise ValueError("missing IHDR")
    w, h = struct.unpack(">II", data[16:24])
    return w, h


def git_tracked(repo_path, rel_path):
    r = subprocess.run(
        ["git", "-C", repo_path, "ls-files", "--error-unmatch", rel_path],
        capture_output=True, text=True)
    return r.returncode == 0


def parse_viewbox(svg_bytes):
    m = re.search(rb'viewBox\s*=\s*"([^"]+)"', svg_bytes)
    if not m:
        raise ValueError("no viewBox")
    parts = m.group(1).split()
    vw, vh = float(parts[2]), float(parts[3])
    if vw <= 0 or vh <= 0:
        raise ValueError("bad viewBox")
    return vw, vh


def expected_dims(entry, svg_bytes):
    vw, vh = parse_viewbox(svg_bytes)
    target = float(entry["render"]["target"])
    k = (target / max(vw, vh) if entry["render"]["mode"] == "long_side"
         else target / vw)
    return max(1, round(vw * k)), max(1, round(vh * k))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    check(os.path.isfile(MANIFEST), "missing manifest %s" % MANIFEST)
    if _failures:
        report()
        return
    with open(MANIFEST, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    assets = manifest.get("assets", [])
    check(len(assets) > 0, "manifest declares no assets")

    seen_outputs = set()
    for entry in assets:
        out_rel = entry["output"]
        label = out_rel
        check(out_rel not in seen_outputs,
              "%s: duplicate output entry" % label)
        seen_outputs.add(out_rel)
        check(bool(entry.get("role")), "%s: missing role" % label)

        repo_path = os.path.join(UPSTREAM, entry["source_repo"])
        src = os.path.join(repo_path, entry["source_path"])
        if not check(os.path.isfile(src),
                     "%s: upstream source missing: %s" % (label, src)):
            continue
        with open(src, "rb") as f:
            src_bytes = f.read()
        check(sha256_bytes(src_bytes) == entry["source_sha256"],
              "%s: upstream source hash mismatch (source changed or not "
              "genuine): %s" % (label, entry["source_path"]))
        check(git_tracked(repo_path, entry["source_path"]),
              "%s: source not tracked in git repo %s (not genuine "
              "upstream content)" % (label, entry["source_repo"]))

        out = os.path.join(GRAPHICS, out_rel)
        if not check(os.path.isfile(out),
                     "%s: staged output missing" % label):
            continue
        with open(out, "rb") as f:
            out_bytes = f.read()
        check(len(out_bytes) > 0, "%s: staged output is empty" % label)
        try:
            w, h = parse_png(out_bytes)
        except ValueError as e:
            check(False, "%s: bad PNG (%s)" % (label, e))
            continue
        check((w, h) == (entry.get("output_width"), entry.get("output_height")),
              "%s: staged %dx%d != manifest %sx%s"
              % (label, w, h, entry.get("output_width"),
                 entry.get("output_height")))
        try:
            ew, eh = expected_dims(entry, src_bytes)
            check((w, h) == (ew, eh),
                  "%s: staged %dx%d != render rule %dx%d" % (label, w, h, ew, eh))
        except ValueError as e:
            check(False, "%s: cannot derive render rule (%s)" % (label, e))
        check(sha256_bytes(out_bytes) == entry.get("output_sha256"),
              "%s: staged output hash mismatch vs manifest" % label)
        if args.verbose:
            print("ok %s  %dx%d  %d bytes" % (label, w, h, len(out_bytes)))

    # No unmanaged files in gen/.
    on_disk = set(os.listdir(GEN_DIR)) if os.path.isdir(GEN_DIR) else set()
    expected_files = {a["output"].split("/", 1)[1] for a in assets}
    for stray in sorted(on_disk - expected_files):
        check(False, "unmanaged file in gen/: %s" % stray)

    # Determinism / freshness: re-render and compare with staged bytes.
    gen = os.path.join(GRAPHICS, "generate_from_upstream.py")
    if os.path.isfile(gen):
        r = subprocess.run(["python3", gen, "--verify-only"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            msg = (r.stderr or r.stdout or "").strip()
            if "cairosvg" in msg or "No module named" in msg:
                print("NOTE: cairosvg unavailable; skipped re-render "
                      "determinism check")
            else:
                check(False, "re-render verification failed:\n%s" % msg)
        else:
            global _checks
            _checks += 1
            if args.verbose:
                print("ok re-render determinism (byte-identical)")

    report()


def report():
    if _failures:
        print("r1_genuine_graphics_test: FAIL (%d checks)" % _checks)
        for f in _failures:
            print("  FAIL: " + f)
        sys.exit(1)
    print("r1_genuine_graphics_test: PASS (%d checks)" % _checks)


if __name__ == "__main__":
    main()
