#!/usr/bin/env python3
"""patch_efile_exports.py -- give the port's EFILE.E32 the export directory a
genuine file server has.

Why
---
A Symbian file system module (FSY) inherits CFileSystem, CMountCB, CFileCB and
TDrive from the file server and calls their base implementations, so its PE2
import block names the file server itself: provider "efile", ordinals from
fileserver/eabi/efileu.def.  On a device those bind against EFILE.EXE's export
directory.  The port's EFILE.E32 is packed from the genuine EFILE.A/F32.A/EFSRV.A
objects without one (genuine/build_efile.py packs it with no export table), so
the FSY cannot bind and the file server can never install a local file system.

This script stamps the directory in, using EFILE.elf's own symbol table so the
entries are the real, current addresses of those functions - no hardcoded
addresses and no per-symbol port table.  The slot comes from the
`.genuine_exp` pad that genuine/efile/port_stubs.S reserves inside .text
(link_efile.ld keeps it there, which is where pack_multi.py requires an export
directory to be), so nothing moves: the image only grows by the table and its
header fields are restamped.

Everything it needs is in this port's own files; kernelhwsrv/ is read only.

Usage (from qemu-port/):
  python3 genuine/efile/patch_efile_exports.py            # patch + verify
  python3 genuine/efile/patch_efile_exports.py --check    # verify only

Run it after every rebuild of genuine/build/EFILE.E32 (the kernel prints
"file server image has no export directory" when it is missing, and
`make kernfull` re-runs it).
"""
import argparse
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GEN = HERE.parent
PORT = GEN.parent
REPO = PORT.parent
TOOLS = PORT / "tools"
FS = REPO / "kernelhwsrv" / "userlibandfileserver" / "fileserver"
E32 = GEN / "build" / "EFILE.E32"
ELF = GEN / "build" / "EFILE.elf"
DEF = FS / "eabi" / "efileu.def"
PAD_SYMBOL = "_genuine_export_base"
STUB_SYMBOL = "_port_efile_export_stub"
CODE_BASE = 0x400000

# efileu.def ordinals this port's file server image does not emit, and why they
# may point at the fail-closed UD2 stub instead of code:
#   _ZTI*         type_info objects.  Every image in this port is built
#                 -fno-rtti, so no typeid/dynamic_cast can call them.
#   Get*/...      the plugin request helpers (sf_plugin_shim.cpp), which this
#                 port's file server does not link.
# The list is not "trust me": patch() recomputes it from EFILE.elf and then
# checks it against the file system module that binds these ordinals
# (genuine/efile/localfs) - if that module ever imports one of them, the patch
# fails instead of handing it a dead entry point.
STUB_REASONS = {
    "_ZTI": "RTTI type_info object, absent in a -fno-rtti image",
    "_Z10GetNewName": "plugin request helper, not linked into this file server",
    "_Z15GetModifiedTime": "plugin request helper, not linked into this file server",
    "_Z17GetFileAccessInfo": "plugin request helper, not linked into this file server",
    "_Z6GetAtt": "plugin request helper, not linked into this file server",
    "_Z7GetName": "plugin request helper, not linked into this file server",
    "_Z7GetPath": "plugin request helper, not linked into this file server",
}
FSY_BUILDER = HERE / "localfs" / "build_local_fsy.py"

sys.path.insert(0, str(TOOLS))
import genuine_build as gb  # noqa: E402  (elf_symbols, patch_exports)


def tool_env():
    return {k: v for k, v in __import__("os").environ.items()
            if k != "LD_LIBRARY_PATH"}


def def_ordinals():
    """[(ordinal, symbol)] from the genuine eabi/efileu.def, ordinal order."""
    out = []
    for line in DEF.read_text(errors="replace").splitlines():
        line = line.split(";", 1)[0].strip()
        if not line or line.upper().startswith(("EXPORTS", "IMPORTS", "NAME")):
            continue
        m = re.match(r"(\S+)\s+@\s+(\d+)", line)
        if not m:
            raise SystemExit(f"{DEF}: cannot parse export line {line!r}")
        out.append((int(m.group(2)), m.group(1)))
    out.sort()
    if [o for o, _ in out] != list(range(1, len(out) + 1)):
        raise SystemExit(f"{DEF}: ordinals are not contiguous 1..N")
    return out


def check(exports):
    blob = E32.read_bytes()
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    code_off, = struct.unpack_from("<I", blob, 100)
    if exp_count == 0 or exp_off == 0:
        print(f"FAIL: {E32.name} has no export directory (want {len(exports)} "
              f"entries from {DEF.name})")
        return False
    if exp_count != len(exports):
        print(f"FAIL: {E32.name} exports {exp_count}, {DEF.name} has "
              f"{len(exports)}")
        return False
    code_size, = struct.unpack_from("<i", blob, 96)
    bad = 0
    for k in range(exp_count):
        entry, = struct.unpack_from("<I", blob, exp_off + 4 * k)
        if not 0 <= entry < code_size:
            bad += 1
    if bad:
        print(f"FAIL: {E32.name} has {bad} export entries outside the code")
        return False
    print(f"PASS: {E32.name} uid1={struct.unpack_from('<I', blob, 0)[0]:#x} "
          f"exports={exp_count}@{exp_off:#x} code_off={code_off:#x} "
          f"code_size={code_size:#x} all entries in code")
    return True


def stub_reason(sym):
    for prefix, why in STUB_REASONS.items():
        if sym.startswith(prefix):
            return why
    return None


def fsy_efile_ordinals():
    """Ordinals from efileu.def that the local file system module imports."""
    sys.path.insert(0, str(TOOLS))
    sys.path.insert(0, str(GEN))
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_local_fsy", FSY_BUILDER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    p1 = mod.OBJ / "pass1.elf"
    if not p1.is_file():
        return None
    defs = {key: mod.parse_def(path) for key, path in mod.PROVIDERS}
    imports, runtime, unknown, ambiguous = mod.classify(p1, defs)
    return sorted(o for _, o in imports["efile"])


def patch(exports):
    if not ELF.is_file():
        raise SystemExit(f"missing {ELF}: build EFILE first "
                         "(python3 genuine/build_efile.py)")
    symbols = gb.elf_symbols(ELF.read_bytes())
    for sym in (PAD_SYMBOL, STUB_SYMBOL):
        if sym not in symbols:
            raise SystemExit(f"{ELF.name} has no {sym}: rebuild EFILE with "
                             "genuine/efile/port_stubs.S")
    pad_off = symbols[PAD_SYMBOL][0] - CODE_BASE
    stub_off = symbols[STUB_SYMBOL][0] - CODE_BASE
    if not 0 <= pad_off < 4_000_000 or not 0 <= stub_off < 4_000_000:
        raise SystemExit("export pad or stub is not a code offset")
    targets, stubbed = [], []
    for ordinal, sym in exports:
        if sym not in symbols:
            why = stub_reason(sym)
            if not why:
                raise SystemExit(
                    f"ordinal {ordinal} {sym} has no symbol in {ELF.name} and "
                    "no documented stub reason")
            stubbed.append((ordinal, sym, why))
            targets.append(stub_off)
            continue
        off = symbols[sym][0] - CODE_BASE
        if not 0 <= off < 4_000_000:
            raise SystemExit(f"ordinal {ordinal} {sym} is not in the code")
        targets.append(off)
    # A stubbed ordinal must be one no file system module imports: the FSY
    # binds this provider's ordinals by number, so a stub it calls would be a
    # dead entry point it did bind.
    fsy = fsy_efile_ordinals()
    if fsy is not None:
        stubbed_ords = {o for o, _, _ in stubbed}
        taken = sorted(stubbed_ords & set(fsy))
        if taken:
            raise SystemExit(
                "the file system module imports ordinals this image can only "
                f"stub: {taken} - link the symbols instead of stubbing")
        print(f"   file system module imports {len(fsy)} efile ordinals; "
              f"none of the {len(stubbed)} stubbed ones")
    gb.patch_exports(E32, pad_off, targets, make_dll=False)
    print(f"patched {E32.name}: {len(targets)} ordinals from {DEF.name} at "
          f"code+{pad_off:#x}, {len(stubbed)} fail-closed stubs")
    for ordinal, sym, why in stubbed:
        print(f"   ord {ordinal:3d} {sym}: {why}")



def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="verify only")
    a = ap.parse_args()
    if not E32.is_file():
        raise SystemExit(f"missing {E32}")
    exports = def_ordinals()
    if not a.check:
        patch(exports)
    ok = check(exports)
    if ok:
        subprocess.run([sys.executable, str(TOOLS / "e32read.py"), str(E32),
                        "--quiet"], check=True, env=tool_env())
        print("e32read PASS")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
