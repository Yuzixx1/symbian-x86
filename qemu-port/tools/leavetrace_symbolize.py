#!/usr/bin/env python3
"""Symbolize LEAVETRACE ra= addresses against the port's genuine ELF builds.

Reads a serial log, extracts every "e32run: <NAME>.DLL resident code=<base>"
/ "<NAME>.E32 resident code=<base>" line into an image table, then for each
LEAVETRACE line prints pid/thr, reason, ra, the owning image and the nearest
symbol (nm on the matching obj/*.elf, runtime = elf_vaddr - 0x400000 + base).

Usage: python3 tools/leavetrace_symbolize.py <log> [ra-hex ...]
"""
import re
import subprocess
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
GENUINE = PORT / "genuine"

# image stem -> elf (the pass1 elf carries the original symbol table shape)
ELVES = {}
for p in GENUINE.glob("*/obj/*.elf"):
    stem = p.name.replace("_pass1", "").replace(".elf", "").upper()
    if stem not in ELVES:
        ELVES[stem] = p
for p in GENUINE.glob("*/obj/*.elf"):
    pass


def image_table(log_text):
    tab = []
    for m in re.finditer(
            r"e32run: ([A-Z0-9_]+)\.(E32|DLL) resident code=([0-9a-f]+)",
            log_text):
        tab.append((m.group(1), m.group(2), int(m.group(3), 16)))
    return tab


def elf_syms(elf):
    try:
        out = subprocess.run(["nm", "-C", "--defined-only", str(elf)],
                             capture_output=True, text=True, timeout=60)
        syms = []
        for ln in out.stdout.splitlines():
            parts = ln.split(None, 2)
            if len(parts) == 3 and parts[0].strip(":"):
                try:
                    syms.append((int(parts[0], 16), parts[2]))
                except ValueError:
                    pass
        syms.sort()
        return syms
    except Exception:
        return []


def owner(ra, tab):
    best = None
    for stem, kind, base in tab:
        # image size unknown; accept if within 4 MiB of the base
        if base <= ra < base + 0x400000:
            d = ra - base
            if best is None or d < best[1]:
                best = (stem, d, base)
    return best


def main():
    log = Path(sys.argv[1])
    text = log.read_text(errors="ignore")
    tab = image_table(text)
    ras = sys.argv[2:]
    lines = re.findall(r"LEAVETRACE: (\S+) reason=(-?\d+) ra=([0-9a-f]+) "
                       r"pid=(\d+) thr=(\d+)", text)
    if not ras:
        seen = set()
        uniq = []
        for kind, reason, ra, pid, thr in lines:
            key = (kind, reason, ra)
            if key in seen:
                continue
            seen.add(key)
            uniq.append((kind, reason, ra, pid, thr, lines.count(
                (kind, reason, ra, pid, thr))))
        targets = uniq
    else:
        targets = []
        for ra in ras:
            want = ra.lower().removeprefix("0x")
            for kind, reason, r2, pid, thr in lines:
                if r2 == want or r2.lstrip("0") == want.lstrip("0"):
                    targets.append((kind, reason, r2, pid, thr, 1))
    for kind, reason, ra, pid, thr, count in targets:
        rai = int(ra, 16)
        own = owner(rai, tab)
        sym = ""
        if own:
            stem = own[0]
            elf = ELVES.get(stem)
            if elf:
                syms = elf_syms(elf)
                vaddr = own[1] + 0x400000
                below = [s for s in syms if s[0] <= vaddr]
                if below:
                    s = below[-1]
                    sym = f"{stem}: {s[1]} +0x{vaddr - s[0]:x} (elf {s[0]:x})"
                else:
                    sym = f"{stem}: no symbol below elf {vaddr:x}"
            else:
                sym = f"{stem}: (no elf in obj/)"
        print(f"{kind} reason={reason} ra={ra} pid={pid} thr={thr} "
              f"x{count} -> {sym or 'no owning image'}")


if __name__ == "__main__":
    main()
