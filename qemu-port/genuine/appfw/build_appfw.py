#!/usr/bin/env python3
"""build_appfw.py -- build the GENUINE APPARC, APFILE and APGRFX DLLs.

Sources are the unmodified files named by the real MMPs in
upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture (read-only):

  group/APPARC.MMP   target apparc.dll  UID 0x1000008D 0x10003A3D
                     12 sources in ../apparc, no deffile statement -> the
                     reference build's eabi/APPARCU.DEF is the export order.
  group/APFILE.MMP   target apfile.dll  UID 0x1000008D 0x10003A3B
                     non-UIF branch: apfile_legacy.def ->
                     eabi/apfile_legacyu.def, macro
                     UI_FRAMEWORKS_V1_REMNANT_FOR_JAVA_MIDLET_INSTALLER,
                     and apinstallationmonitor.cpp is the #ifndef UIF source.
  group/APGRFX.MMP   target apgrfx.dll  UID 0x1000008D 0x10003A3C
                     non-UIF branch: apgrfx_legacy.def ->
                     eabi/apgrfx_legacyu.def, macro
                     SYMBIAN_SUPPORT_UI_FRAMEWORKS_V1, and no apgupdate.cpp
                     (that is the UIF branch's extra source).

These three DLLs are the link dependencies of the genuine APLIST/APSERV
images (genuine/aplist/build_aplist.py binds their import blocks from the
same eabi .def files) and of UIKON's eiksrv; the aplist worker compiles
APMIME in, and these three DLLs are its resident providers.

Conventions (compile flags, define set, include roots, link script, parse_def,
CODE_BASE) are imported from tools/genuine_build.py.  PE2 packing with N
provider blocks is genuine/pack_multi.py; the two-pass link that yields both a
PE2 import section and a genuine export directory is the one
genuine/aplist/build_aplist.py and genuine/uikon/build_uikon.py use.

APMIME is compiled into each image (the four apmime translation units), the
same choice build_aplist.py makes: there is no resident APMIME DLL for the
loader to bind against.

Stubs for absent components (ESTOR, ECOM, CENREP, CAF) live only in
genuine/appfw/imports/, declared by substitute headers in imports/inc/ and
implemented in imports/*.cpp, with the honest-failure behaviour the aplist
chunk documents.  The generated fallback (a zero-return stub asm unit) is
expected to stay empty; tools/r1_genuine_appfw_test.py fails if it is not.

Usage (from qemu-port/):
  python3 genuine/appfw/build_appfw.py                  # all three images
  python3 genuine/appfw/build_appfw.py --module apparc  # one image
  python3 genuine/appfw/build_appfw.py --compile-only   # report imports/stubs
"""

import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/appfw
PORT = HERE.parent.parent                        # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

# The aplist chunk carries the proven helpers (def grammar, ELF symbol
# reader, casefold builder, trap/entry/thunk generation); the appfw-specific
# module table, provider list and sources live here.
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine" / "aplist"))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb                        # noqa: E402
import pack_multi                                 # noqa: E402
import build_aplist as base                       # noqa: E402 (helpers)
from elf2e32 import K_MAX_IMPORT_DLLS             # noqa: E402
from mke32 import (KImageCrcInitialiser, KDynamicLibraryUidValue,  # noqa: E402
                   uid_checksum, crc32_symbian, KImageDll)

AARCH = base.AARCH
EKA = base.EKA
APPARC_SRC = AARCH / "apparc"
APFILE_SRC = AARCH / "apfile"
APGRFX_SRC = AARCH / "apgrfx"
APSERV_SRC = AARCH / "apserv"
APLIST_SRC = AARCH / "aplist"
APMIME_SRC = base.APMIME_SRC
WSERV = base.WSERV
GDI = base.GDI
BITGDI = base.BITGDI
FBS = base.FBS
SCREENDRIVER = base.SCREENDRIVER
FSERV = base.FSERV
UIKON = base.UIKON
APPUTILS = base.APPUTILS
APMIME = base.APMIME
ECOM_INC = base.ECOM
APMIME = base.APMIME

INC_GEN = HERE / "inc"                  # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

IAT_ALIGN = 16
CODE_BASE = gb.CODE_BASE

APMIME_SOURCES = base.APMIME_SOURCES

CASEFOLD_DIRS = {
    "": [AARCH / "inc", AARCH / "traces",
         APPARC_SRC, APFILE_SRC, APGRFX_SRC, APSERV_SRC, APLIST_SRC,
         APPUTILS, APMIME,
         ECOM_INC,
         WSERV / "inc",
         GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
         UIKON / "coreinc", EKA / "include", FSERV,
         IMPORTS / "inc"],
    # <ecom/ecom.h> and <ecom/implementationinformation.h> keep their
    # directory spelling; the plug-in framework's own include dir has them.
    "ecom": [ECOM_INC, IMPORTS / "inc"],
    # <gdi.h>/<fbs.h>/<bitstd.h> reach into the graphics component's own
    # include prefix, as the epoc32/include layout had it, and
    # <graphics/windowserverconstants.h> lives in the window server's
    # Graphics/ subdirectory.
    "graphics": [WSERV / "inc" / "graphics", WSERV / "inc" / "Graphics",
                 WSERV / "inc", GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc"],
    "Graphics": [WSERV / "inc" / "Graphics", WSERV / "inc" / "graphics",
                 WSERV / "inc", GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc"],
    "graphics/gdi": [GDI / "inc"],
    "Graphics/gdi": [GDI / "inc"],
    "graphics/bitgdi": [BITGDI / "inc"],
    "bitgdi": [BITGDI / "inc"],
    "graphics/fbs": [FBS / "inc"],
}

# The graphics chunk's substitute headers (FNTSTR's fntstore.h, OPENFONT's
# openfont.h): <fbs.h>/<apgicnfl.h> reach them.  Read-only reuse, the same one
# build_aplist.py and build_uikon.py do, and placed AFTER this chunk's own
# imports/inc so a name this chunk substitutes is never shadowed by it.
GFX_IMPORTS = PORT / "genuine" / "gdi" / "imports" / "inc"

MODULES = {
    "apparc": {
        # APPARC.MMP: target apparc.dll, UID 0x1000008D 0x10003A3D,
        # CAPABILITY All -Tcb, SOURCEPATH ../apparc, no deffile statement, so
        # the reference build's exported order is eabi/APPARCU.DEF.
        "uid2": 0x1000008D,
        "uid3": 0x10003A3D,
        "def": AARCH / "eabi" / "APPARCU.DEF",
        "mmp": AARCH / "group" / "APPARC.MMP",
        "srcpath": APPARC_SRC,
        "sources": ["APACMDLN.CPP", "APAFLREC.CPP", "APAID.CPP",
                    "APADBASE.CPP", "APAMDR.CPP", "APASTD.CPP", "APPARC.CPP",
                    "apaapp.cpp", "apadoc.cpp", "apaproc.cpp",
                    "ApaAppServer.cpp", "ApaAppClient.cpp"],
        "extra": APMIME_SOURCES,
        "defines": [],
        "incs": [AARCH / "inc", APPARC_SRC, APSERV_SRC, APFILE_SRC,
                 APGRFX_SRC],
        "extra_flags": ["-include", str(IMPORTS / "appfw_prefix.h")],
    },
    "apfile": {
        # APFILE.MMP, non-UIF branch: deffile apfile_legacy.def ->
        # eabi/apfile_legacyu.def; macro UI_FRAMEWORKS_V1_REMNANT_FOR_JAVA_
        # MIDLET_INSTALLER; apinstallationmonitor.cpp is the #ifndef
        # SYMBIAN_UNIVERSAL_INSTALL_FRAMEWORK source, so it belongs here.
        "uid2": 0x1000008D,
        "uid3": 0x10003A3B,
        "def": AARCH / "eabi" / "apfile_legacyu.def",
        "mmp": AARCH / "group" / "APFILE.MMP",
        "srcpath": APFILE_SRC,
        "sources": ["APFREC.CPP", "APFSTD.CPP", "APRuleBased.CPP",
                    "ApLaunchChecker.cpp", "apfmimecontentpolicy.cpp",
                    "apinstallationmonitor.cpp"],
        "extra": APMIME_SOURCES,
        "defines": ["UI_FRAMEWORKS_V1_REMNANT_FOR_JAVA_MIDLET_INSTALLER"],
        "incs": [AARCH / "inc", APFILE_SRC, APPARC_SRC, APGRFX_SRC,
                 APSERV_SRC],
        "extra_flags": ["-include", str(IMPORTS / "appfw_prefix.h")],
    },
    "apgrfx": {
        # APGRFX.MMP, non-UIF branch: deffile apgrfx_legacy.def ->
        # eabi/apgrfx_legacyu.def; apgupdate.cpp is UIF-only, so not here.
        "uid2": 0x1000008D,
        "uid3": 0x10003A3C,
        "def": AARCH / "eabi" / "apgrfx_legacyu.def",
        "mmp": AARCH / "group" / "APGRFX.MMP",
        "srcpath": APGRFX_SRC,
        "sources": ["APGCTL.CPP", "APGDOOR.CPP", "APGICNFL.CPP", "APGSTD.CPP",
                    "APGTASK.CPP", "APGWGNAM.CPP", "APGCLI.CPP",
                    "apgstart.cpp", "apgrecog.cpp", "APGPRIV.CPP",
                    "apgnotif.cpp", "APSCLI.CPP", "apgconstdata.cpp",
                    "apsecutils.cpp"],
        "extra": APMIME_SOURCES,
        "defines": ["SYMBIAN_SUPPORT_UI_FRAMEWORKS_V1"],
        "incs": [AARCH / "inc", APGRFX_SRC, APPARC_SRC, APFILE_SRC],
        "extra_flags": ["-include", str(IMPORTS / "appfw_prefix.h")],
    },
}

# Providers, in import-block resolution order.  Each 1-based ordinal comes from
# its genuine eabi/gcc .def; APPARC/APFILE/APGRFX import from each other and
# from apserv (APFILE.MMP and APGRFX.MMP both link apserv.lib), and the defs
# are the same ones genuine/aplist binds against, so ordinals agree across
# every genuine image in the tree.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", base.KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("ws32", WSERV / "eabi" / "WS322U.DEF"),
    ("bafl", base.UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("apparc", AARCH / "eabi" / "APPARCU.DEF"),
    ("apfile", AARCH / "eabi" / "apfile_legacyu.def"),
    ("apgrfx", AARCH / "eabi" / "apgrfx_legacyu.def"),
    ("apserv", AARCH / "eabi" / "apserv_legacyu.def"),
    # the genuine stream store: stream/store symbols bind ESTOR.DLL ordinals
    ("estor", REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
     / "persistentstorage" / "store" / "eabi" / "estor3.def"),
]

# Same trap policy as the aplist chunk: ABSENT slots and RTTI/vtable objects a
# -fno-rtti build cannot emit have no body and must point at the missing-export
# trap; anything else missing is fatal, never silently dropped.
NO_SOURCE_TRAP_PREFIXES = ("_ZTI", "_ZTS", "_ZTV")


def includes_for(mod):
    incs = list(mod["incs"]) + [INC_GEN, IMPORTS / "inc"] + \
        list(gb.GENUINE_INCLUDES)
    if GFX_IMPORTS.is_dir():
        incs.append(GFX_IMPORTS)
    return incs


def build_include_tree():
    """Recreate the epoc32/include layout as a case-folded symlink tree.

    Rebuilt from scratch on each run (unlike the aplist tree, which is
    incremental) so this chunk's tree can never inherit a stale alias."""
    import shutil
    for sub, dirs in CASEFOLD_DIRS.items():
        target_dir = INC_GEN / sub
        if target_dir.exists():
            shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True)
        files = []
        for srcdir in dirs:
            if not Path(srcdir).is_dir():
                raise SystemExit(f"missing include source dir: {srcdir}")
            files += sorted((f for f in Path(srcdir).iterdir() if f.is_file()),
                            key=lambda p: (p.name, str(p)))
        # Exact spellings claim their own name first, then case-folded aliases
        # fill in what is left, so a file never wins a folded name by readdir
        # order over the real header that carries it.
        for f in files:
            link = target_dir / f.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(Path(f).resolve())
        for f in files:
            for alias in (f.name.lower(), f.stem.lower() + f.suffix.lower(),
                          f.stem.lower() + f.suffix, f.name.upper()):
                link = target_dir / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(Path(f).resolve())


def provider_tables():
    out = []
    for key, deff in PROVIDER_DEFS:
        if not Path(deff).exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        out.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return out


def compile_one(src, obj, incs, defines, extra_flags=()):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    comp = "g++" if src.suffix.upper() in (".CPP", ".CC", ".CXX", ".C") \
        else "gcc"
    cmd = [comp] + list(gb.COMPILE_FLAGS) + list(extra_flags)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if r.returncode:
        sys.stderr.write((r.stdout or "")[-6000:] + (r.stderr or "")[-6000:])
        raise SystemExit(f"[{name_of(src)}] compile failed: {src}")


def name_of(src):
    return Path(src).stem


def run_tool(*args):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode:
        sys.stderr.write((r.stdout or "")[-4000:] + (r.stderr or "")[-4000:])
    return r.returncode


def build_module(name, mod, compile_only=False):
    incs = includes_for(mod)
    defines = list(gb.GENUINE_DEFINES) + list(mod["defines"])
    extra_flags = list(mod["extra_flags"])
    # Port-owned source overrides from build_aplist.py (e.g. the APGWGNAM.CPP
    # window-group-name clamp) must also apply when this script builds APGRFX.
    overrides = dict(getattr(base, "APGWGNAM_SRC_OVERRIDES", {}))
    overrides.update(mod.get("src_overrides", {}))
    sources = [overrides.get(s, mod["srcpath"] / s) for s in mod["sources"]] + \
        list(mod["extra"]) + sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines, extra_flags)
        objs.append(obj)

    undef = base.undefined_in(objs) - base.defined_symbols(objs)
    order = {key: idx for idx, (key, _) in enumerate(PROVIDER_DEFS)}
    providers = [(key, {n: o for o, n in gb.parse_def(deff)})
                 for key, deff in PROVIDER_DEFS]
    imports, stubs = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":
            continue  # libgcc
        for key, table in providers:
            if key != name and sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], 999), i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    if compile_only:
        counts = {}
        for _sym, key, _ in imports:
            counts[key] = counts.get(key, 0) + 1
        print("    blocks: " + ", ".join(f"{k}={v}"
                                         for k, v in sorted(counts.items())))
        for s in stubs:
            print(f"    stub {s}")
        return None

    exports = base.def_entries(mod["def"])
    defined = base.defined_symbols(objs)
    missing = [(o, n, ab) for o, n, ab in exports if n not in defined]
    traps = [(o, n, ab) for o, n, ab in missing
             if ab or n.startswith(NO_SOURCE_TRAP_PREFIXES)]
    fatal = [(o, n, ab) for o, n, ab in missing
             if not ab and not n.startswith(NO_SOURCE_TRAP_PREFIXES)]
    if fatal:
        raise SystemExit(f"[{name}] exports with no body and no trap policy "
                         f"(first 8): {[(o, n) for o, n, _ in fatal[:8]]}")

    extra_objs = []
    if traps:
        body = ["/* Generated by genuine/appfw/build_appfw.py: unimplemented "
                "genuine export slots (ABSENT or RTTI under -fno-rtti). */\n"
                ".section .text\n"]
        seen = set()
        for ordinal, exp, _ in traps:
            if exp in seen:
                continue
            seen.add(exp)
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(base.write_asm(OBJ / f"{name}_traps.S",
                                         "".join(body)))
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name, "def": str(mod["def"]),
         "trapped": [{"ordinal": o, "name": n, "absent": ab}
                     for o, n, ab in traps]}, indent=1) + "\n")
    print(f"[{name}] {len(traps)} trapped export slots, "
          f"{len(exports) - len(traps)} genuine bodies")

    # Fallback generated stubs: expected empty because imports/*.cpp covers
    # the absent components explicitly; r1_genuine_appfw_test.py fails if not.
    stub_objs = []
    stub_src = IMPORTS / f"{name}_stubs.S"
    if stubs:
        stub_body = [f"/* Generated by genuine/appfw/build_appfw.py: {name} "
                     f"fallback stubs. */\n.section .text\n"]
        for sym in stubs:
            stub_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                             "    xor %eax, %eax\n    ret\n"
                             f".size {sym}, .-{sym}\n")
        stub_body.append('.section .note.GNU-stack,"",@progbits\n')
        stub_objs.append(base.write_asm(stub_src, "".join(stub_body)))
    elif stub_src.exists():
        stub_src.unlink()                      # stale from an earlier build
    (OBJ / f"{name}_stubs.json").write_text(
        json.dumps({"module": name, "stubs": stubs}, indent=1) + "\n")

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   '.global _genuine_export_base\n_genuine_export_base:\n'
                   f'.space {4 * len(exports)}\n')
    pad_obj = OBJ / f"{name}_export_pad.o"
    if run_tool("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)):
        raise SystemExit(f"[{name}] export pad asm failed")

    entry_obj = base.write_asm(OBJ / f"{name}_entry.S", base.ENTRY_STUB)
    thunk_body = [f"/* Generated by genuine/appfw/build_appfw.py: PE2 import "
                  f"thunks for {name}. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n"
                          f"{sym}:\n    jmp *{sym}_slot\n"
                          f".size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = base.write_asm(OBJ / f"{name}_thunks.S", "".join(thunk_body))

    blocks = []
    for sym, key, ord_ in imports:
        if not blocks or blocks[-1][0] != key:
            blocks.append([key, []])
        blocks[-1][1].append(ord_)
    if len(blocks) > K_MAX_IMPORT_DLLS:
        raise SystemExit(f"[{name}] {len(blocks)} provider blocks exceed the "
                         f"loader's KE32MaxImportDlls={K_MAX_IMPORT_DLLS}: "
                         f"{[b[0] for b in blocks]}; move the fewest-symbol "
                         f"provider's symbols into genuine/appfw/imports/")
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    script = HERE / "link_dll_appfw.ld"
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj] + stub_objs + extra_objs

    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [base.libgcc()]
    if run_tool(*ld1):
        raise SystemExit(f"[{name}] pass1 link failed")

    iat_start = (base.text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {base.text_end(pass1):#x} -> IAT at "
          f"{iat_start:#x} ({len(imports)} slots / {len(blocks)} provider(s))")

    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [base.libgcc()]
    if run_tool(*ld2):
        raise SystemExit(f"[{name}] final link failed")

    symbols = base.elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp, _ in exports:
        if exp not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} has no ELF "
                             "symbol (not implemented, not trapped)")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, mod["uid2"],
                     mod["uid3"], uid_checksum(KDynamicLibraryUidValue,
                                               mod["uid2"], mod["uid3"]))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96, max(text_size,
                                         export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.DLL"
    out.write_bytes(bytes(blob))
    print(f"[{name}] exports={len(targets)} dir code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out



def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--module", choices=sorted(MODULES), action="append",
                        help="build only this image (repeatable; default all)")
    parser.add_argument("--compile-only", action="store_true",
                        help="compile and report imports/stubs only")
    args = parser.parse_args()
    modules = args.module or ["apparc", "apfile", "apgrfx"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    built = []
    for name in modules:
        out = build_module(name, MODULES[name], args.compile_only)
        if out:
            if run_tool(sys.executable, TOOLS / "e32read.py", out, "--quiet"):
                raise SystemExit(f"[{name}] e32read rejected {out}")
            print(f"[{name}] e32read: OK")
            built.append(out)
    for out in built:
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
