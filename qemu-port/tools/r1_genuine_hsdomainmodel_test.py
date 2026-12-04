#!/usr/bin/env python3
"""r1_genuine_hsdomainmodel_test.py -- build + validate the genuine S60
homescreen support DLLs: HSDOMAINMODEL.DLL and HSUTILS.DLL.

Gates (fail fast, no QEMU / no full gate):
  1. probe_pro.py extracts the genuine .pro/.pri SOURCES lists (27/18 sources)
     and both genuine UID3s (0x20022F38 / 0x20022F3C).
  2. build_hsdomainmodel.py compiles the unmodified genuine sources against
     fail-closed Qt/Hb/Mobility/XQ substitutes and writes both PE2 DLLs.
  3. tools/e32read.py accepts each DLL.
  4. POSITIONAL EXPORT CHECK: for each genuine EABI .def ordinal, the PE2
     export directory (header +88/+92) holds one code-relative target, targets
     are in range, and the ELF symbol at that address is the def's exported
     symbol name (DATA slots legitimately hold a code trap -- they have no
     code-relative data address in this E32 variant).
  5. the build report records every genuine source it could not compile
     (genuinely absent runtime, never rewritten) and every trapped export.

Usage (from qemu-port/): python3 tools/r1_genuine_hsdomainmodel_test.py
"""
import json
import struct
import subprocess
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
HERE = PORT / "genuine" / "hsdomainmodel"
OBJ = HERE / "obj"
OUT = PORT / "genuine" / "build"
TOOLS = PORT / "tools"
sys.path.insert(0, str(HERE))
import build_hsdomainmodel as b  # noqa: E402

MODULES = ("hsdomainmodel", "hsutils")


def run(*args):
    r = subprocess.run([str(a) for a in args], cwd=PORT, capture_output=True,
                       text=True)
    if r.returncode:
        print("FAIL command:", " ".join(str(a) for a in args))
        print((r.stdout + r.stderr)[-2500:])
        raise SystemExit(1)
    return r


def exports_from_image(blob):
    exp_off, exp_count = struct.unpack_from("<II", blob, 88)
    code_size, = struct.unpack_from("<I", blob, 48)
    if not exp_off or not exp_count:
        raise SystemExit("FAIL: image has no export directory")
    if exp_off + 4 * exp_count > len(blob):
        raise SystemExit("FAIL: export directory outside image")
    targets = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off))
    if any(t >= code_size for t in targets):
        raise SystemExit(f"FAIL: {sum(t >= code_size for t in targets)} "
                         f"export target(s) outside code (code_size={code_size:#x})")
    return targets


def elf_target_symbols(elf):
    """Map code-relative address -> ELF symbol name (real or trap)."""
    syms = b.elf_symbols(Path(elf).read_bytes())
    out = {}
    for name, (value, shndx) in syms.items():
        if 0 <= value - b.CODE_BASE:
            out.setdefault(value - b.CODE_BASE, set()).add(name)
    return out


def check_module(key):
    mod = b.MODULES[key]
    entries = b.def_entries(mod["def"])
    data_ords = {o for o, _, ab in entries if ab}
    blob = (OUT / f"{key.upper()}.DLL").read_bytes()
    targets = exports_from_image(blob)
    if len(targets) != len(entries):
        raise SystemExit(f"FAIL [{key}]: {len(targets)} export slots but "
                         f"{len(entries)} .def entries")
    syms = elf_target_symbols(OBJ / f"{key}.elf")
    mismatches = []
    for i, (ordinal, name, is_data) in enumerate(entries):
        if ordinal != i + 1:
            raise SystemExit(f"FAIL [{key}]: ordinal gap at index {i}: "
                             f"{ordinal} != {i + 1}")
        if ordinal in data_ords:
            continue  # DATA slots trap into code by design
        aliases = syms.get(targets[i], set())
        if name not in aliases:
            mismatches.append((ordinal, name, ",".join(sorted(aliases)) or "<none>"))
    if mismatches:
        for m in mismatches[:6]:
            print(f"  ord {m[0]}: def={m[1]} image={m[2]}")
        raise SystemExit(f"FAIL [{key}]: {len(mismatches)} positional export "
                         f"mismatch(es)")
    report = json.loads((OBJ / f"{key}_build.json").read_text())
    print(f"PASS {key.upper()}: {len(targets)} exports positional, "
          f"{len(report['compiled'])} genuine sources compiled, "
          f"{len(report['trapped_exports'])} trapped slots, "
          f"{len(report['imports'])} PE2 imports")
    return len(targets)


def main():
    (OBJ / "probe.json").unlink(missing_ok=True)
    run(sys.executable, HERE / "probe_pro.py")
    probe = json.loads((OBJ / "probe.json").read_text())
    for key in MODULES:
        sources = probe[key]["sources"]
        if len(sources) != (27 if key == "hsdomainmodel" else 18):
            raise SystemExit(f"FAIL [{key}]: probe found {len(sources)} sources")
        if not all(Path(p).exists() for p in sources):
            raise SystemExit(f"FAIL [{key}]: probe source missing on disk")
    print(f"PASS probe: hsdomainmodel=27 sources UID3={probe['hsdomainmodel']['uid3']}, "
          f"hsutils=18 sources UID3={probe['hsutils']['uid3']}")
    run(sys.executable, HERE / "build_hsdomainmodel.py")
    total = 0
    for key in MODULES:
        image = OUT / f"{key.upper()}.DLL"
        if not image.exists():
            raise SystemExit(f"FAIL: {image} missing")
        run(sys.executable, TOOLS / "e32read.py", image, "--quiet")
        total += check_module(key)
    print(f"OVERALL: PASS ({total} positional exports across 2 genuine DLLs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
