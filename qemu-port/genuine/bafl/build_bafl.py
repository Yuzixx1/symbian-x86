#!/usr/bin/env python3
"""build_bafl.py -- build the GENUINE BAFL.DLL (system services & utilities)
as a PE2 E32 image.

Sources are the unmodified upstream files named by the real MMP in
upstream-symbian/oss.FCL.sf.os.ossrv/lowlevellibsandfws/apputils (read-only,
never written):

  group/BAFL.MMP
      target bafl.dll, UID 0x1000008D/0x10003A0F, sourcepath ../src
      27 sources: babackup BACELL BACLINE BACLIPB BACNTF BADESCA BAFINDF
      BAMATCH BANAMEDPLUGINS BARSC BASCHED BASSND BAUTILS
      BADICTIONARYCOMPRESSION StringPoolAPI StringPoolImplementation
      stringlogger BaRscImpl BaAssert BaRsc2 BaRsRead2 BaRsReadImpl BaSPI
      BaArchiveImpl BaSsndStore BARSREAD
  exports: eabi/BAFLU.def (475 entries, positional)

Output: genuine/build/BAFL.DLL.  This is the genuine .rsc resource parser
(RResourceFile/BARSC/BaRsRead*) and BaflUtils that the substitutes in
genuine/ecom/imports/bafl_stub.cpp and the fntstr tree only stand in for;
wiring BAFL.DLL in as an external provider for ECOM/UIKON belongs to those
owners (drop the stub, add a `bafl` provider block) -- see README.md here.

Conventions (compile flags, define set, casefold include tree, two-pass
exports+imports link, PE2 packing, e32read validation) come from
tools/genuine_build.py and genuine/fonts/fntstr/build_fntstr.py; PE2 packing
with N provider blocks is genuine/pack_multi.py.

Libraries the MMP links that this tree does not ship as genuine DLLs (estor;
charconv is header-only here) are supplied as link-only stubs under
genuine/bafl/imports/ -- ONLY here, never in other components' trees.
CENTRALREPOSITORY is no longer stubbed: the genuine CENTRALREPOSITORY.DLL
(genuine/centralrepo/build_centralrepo.py, genuine/build/CENTRALREPOSITORY.DLL)
is a PE2 provider and the CRepository calls the genuine BAFL sources make bind
to its .def ordinals.  Imports a genuine provider in this tree exports (euser,
efsrv, hal) are real PE2 import slots.

Usage (from qemu-port/):
  python3 genuine/bafl/build_bafl.py
  python3 genuine/bafl/build_bafl.py --compile-only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/bafl
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
      "lowlevellibsandfws" / "apputils")
UPSTORE = (REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
           "persistentstorage" / "store")
CHARCONVFW = (REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" /
              "charconvfw" / "charconv_fw" / "inc")
CRINC = (REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
         "persistentstorage" / "centralrepository" / "include")
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- casefold include tree -------------------------------------------------
# The genuine sources spell includes case-insensitively (<BACELL.H>,
# <bafl/backup_std.h>) exactly as genuine/gdi/build_gdi.py handles; the
# epoc32/include layout is reconstructed as a symlink tree (generated, never
# committed).  The component's own headers (BAUTILS.H, BARSC.H, ...) come from
# apputils/inc -- the GENUINE ones, not a substitute.
CASEFOLD_DIRS = {
    "": [UP / "inc", UP / "src" / "inc", UP / "bsul" / "inc",
         EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
         KH / "halservices" / "hal" / "inc",
         KH / "userlibandfileserver" / "fileserver" / "inc",
         CHARCONVFW, CRINC, IMPORTS / "inc"],
    "bafl": [UP / "inc", IMPORTS / "inc"],
    "bsul": [UP / "bsul" / "inc"],
}

MODULES = {
    # lowlevellibsandfws/apputils/group/BAFL.MMP
    "bafl": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x10003A0F,
        "def": UP / "eabi" / "BAFLu.DEF",
        "rtti": False,          # no libsupc++ in the port: typeinfo is trapped
        "srcsets": [
            (UP / "src", ["babackup.cpp", "BACELL.CPP", "BACLINE.CPP",
                          "BACLIPB.CPP", "BACNTF.CPP", "BADESCA.CPP",
                          "BAFINDF.CPP", "BAMATCH.CPP", "BANAMEDPLUGINS.CPP",
                          "BARSREAD.CPP", "BARSC.CPP", "BASCHED.CPP",
                          "BASSND.CPP", "BAUTILS.CPP",
                          "BADICTIONARYCOMPRESSION.CPP",
                          "StringPoolAPI.cpp", "StringPoolImplementation.cpp",
                          "stringlogger.cpp", "BaRscImpl.cpp", "BaAssert.cpp",
                          "BaRsc2.cpp", "BaRsRead2.cpp",
                          "BaSPI.cpp", "BaArchiveImpl.cpp", "BaSsndStore.cpp"]),
            # BaRsReadImpl.cpp comes from THIS chunk's src/ port copy: the
            # genuine file plus an observation-only BAREAD trace pair
            # (SetBuffer / MovePtrL-overrun) so a guest-side BAFL 4 panic
            # names its buffer (pointer, length, first eight content bytes
            # and the failing bounds).  Same port-copy mechanism as
            # genuine/akngraphics/cdl/src/CdlLibrary.cpp; the upstream file is
            # read-only and never written.
            (HERE / "src", ["BaRsReadImpl.cpp"]),
            # The genuine Standard Compression Scheme for Unicode
            # (TUnicodeExpander/TUnicodeCompressor): BaRscImpl.cpp's
            # DecompressUnicodeL gets it from estor.lib, whose component is
            # not in this tree -- but its USTRM source is, and the ecom build
            # already set the precedent of compiling a linked library's
            # genuine source into the image (ccacheddriveinfo.cpp, domaincli).
            (UPSTORE / "USTRM", ["US_UCMP.CPP"]),
        ],
        "defines": [],
        "incs": [UP / "inc", UP / "src" / "inc", UP / "bsul" / "inc"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  Each entry maps a provider key to the
# genuine .def whose ordinal order that provider's export directory uses; the
# landed N-DLL loader binds a slot from the provider its import block names.
CRDEF = (REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
         "persistentstorage" / "centralrepository" / "eabi" /
         "CENTRALREPOSITORYU.DEF")

PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    # Genuine CENTRALREPOSITORY.DLL (built by genuine/centralrepo/
    # build_centralrepo.py) supplies the CRepository client API CBaSsndStore
    # uses.  Its import block is a real PE2 slot set bound from the genuine
    # client's .def ordinals -- the old imports/centralrepository_stub.cpp is
    # retired.
    ("centralrepository", CRDEF),
]

# HAL.DLL is a port-built provider whose export names are ordinal tokens
# (hal_ord1...) with the genuine MSVC-mangled name in the .def comment:
#   hal_ord1 @ 1 NONAME ; ?Get@HAL@@SAHW4TAttribute@HALData@@AAH@Z
# GCC emits Itanium mangled names, so the mapping to a slot is explicit:
# hal_ord1 is HAL::Get(HALData::TAttribute, TInt&) -- the only HAL entry point
# the genuine BAFL sources call (BAUTILS.CPP:999/1009: ECustomResourceDrive,
# ESystemDrive).
HAL_DEF = PORT / "genuine" / "hal" / "hal_halu.def"
HAL_IMPORTS = {
    "_ZN3HAL3GetEN7HALData10TAttributeERi": 1,   # HAL::Get(TAttribute,TInt&)
}

# Genuine export slots with no implementing source in this build.  Keeping the
# slot (trapped) preserves every later ordinal: with -fno-rtti the
# typeinfo/vtable objects the .def lists are emitted by RVCT but not by this
# toolchain where no key function exists.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI", "_ZTS",               # typeinfo objects
    "_ZTV",                       # vtables
    # BAFLU.def drift: CBaBackupSessionWrapper::CloseServer is an older API
    # the CURRENT sources no longer define (inc/babackup.h only declares
    # CloseAll; RBaBackupSession::CloseServer is private to the client
    # session class).  Trapping keeps every later ordinal positionally
    # correct; calling one panics with its .def ordinal.
    "_ZN23CBaBackupSessionWrapper11CloseServerEv",
)


def trappable(symbol):
    return symbol.startswith(NO_SOURCE_TRAP_PREFIXES)


def euser_ordinals():
    """name -> 1-based EUSER ordinal, from the genuine EABI/gcc def."""
    defs = {}
    for line in (EKA / "bx86gcc" / "euseru.def").read_text(
            encoding="utf-8", errors="ignore").splitlines():
        line = line.split(";", 1)[0].strip()
        if not line:
            continue
        name, _, rest = line.partition("@")
        name = name.strip()
        if not name or not rest.strip():
            continue
        digits = "".join(ch for ch in rest.strip() if ch.isdigit())
        if digits:
            defs[name] = int(digits)
    return defs


def hal_ordinals():
    """mangled name -> 1-based ordinal, from hal_halu.def's comments."""
    defs = {}
    for line in HAL_DEF.read_text(encoding="utf-8", errors="ignore").splitlines():
        code, _, comment = line.partition(";")
        mangled = comment.strip()
        _, _, rest = code.partition("@")
        digits = "".join(ch for ch in rest if ch.isdigit())
        if mangled.startswith("?") and digits:
            defs[mangled] = int(digits)
    return defs


def provider_exports():
    """[(key, {mangled name: 1-based ordinal})] for every importable provider."""
    out = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        out.append((key, {name: ordinal for ordinal, name in gb.parse_def(deff)}))
    if HAL_DEF.exists():
        out.append(("hal", hal_ordinals()))
    return out


# --- shell helpers ---------------------------------------------------------
def run(*args, **kw):
    # The harness exports LD_LIBRARY_PATH pointing at its own libstdc++, which
    # breaks the host cc1plus; strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def build_include_tree():
    """Recreate the epoc32/include layout as a lowercase symlink tree."""
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        for srcdir in dirs:
            if not srcdir.is_dir():
                continue
            for f in srcdir.iterdir():
                if not f.is_file():
                    continue
                for alias in (f.name.lower(), f.stem + f.suffix.lower()):
                    link = d / alias
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())


def compile_one(src, obj, incs, defines, flags):
    if src.suffix in (".S", ".s"):
        r = run("gcc", "-m32", "-c", str(src), "-o", str(obj))
    else:
        cmd = ["g++"] + flags
        cmd += [f"-I{i}" for i in incs]
        cmd += [f"-D{d}" for d in defines]
        cmd += ["-c", str(src), "-o", str(obj)]
        r = run(*cmd)
    if r.returncode:
        raise SystemExit(f"compile failed: {src}")


def defined_symbols(objs):
    r = run("nm", "--defined-only", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def undefined_in(objs):
    r = run("nm", "-u", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, info, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def text_end(elf):
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40) for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


ENTRY_STUB = """
/* Generated by build_bafl.py: image entry stub.  A DLL's real work is done
   on demand from its exported functions. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_bafl.py: PE2 import thunks (one per import slot). */
.section .text
"""


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    r = run("gcc", "-m32", "-c", str(path), "-o", str(obj))
    if r.returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def module_sources(mod):
    sources = []
    for base, names in mod["srcsets"]:
        sources += [base / n for n in names]
    sources += sorted(IMPORTS.glob("*.cpp"))
    return sources


def build_module(name, mod, euser, compile_only=False):
    incs = [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
           [IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    flags = list(gb.COMPILE_FLAGS)
    if mod.get("rtti"):
        flags = [f for f in flags if f != "-fno-rtti"] + ["-frtti"]
    sources = module_sources(mod)
    for src in sources:
        if not src.exists():
            raise SystemExit(f"missing source: {src}")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines, flags)
        objs.append(obj)

    undef = undefined_in(objs) - defined_symbols(objs) - {"__divdi3"}
    providers = provider_exports()
    order = {key: index for index, (key, _) in enumerate(
        PROVIDER_DEFS + [("hal", HAL_DEF)])}
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym in euser:
            imports.append((sym, "euser", euser[sym]))
            continue
        if sym in HAL_IMPORTS:
            imports.append((sym, "hal", HAL_IMPORTS[sym]))
            continue
        for key, table in providers:
            if key != name and sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (order[i[1]], i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"other={len(unknown)}")
    for s in unknown:
        print(f"    {s}")
    if compile_only:
        (OBJ / f"{name}_unknown.json").write_text(json.dumps(
            {"module": name, "unknown": sorted(unknown)}, indent=1) + "\n")
        return None
    if unknown:
        raise SystemExit(f"[{name}] unresolved symbols with no provider: "
                         f"{unknown[:8]}")
    return link_and_pack(name, mod, objs, imports, incs, defines, flags)


def link_and_pack(name, mod, objs, imports, incs, defines, flags):
    # -- exports ---------------------------------------------------------------
    exports = gb.parse_def(mod["def"])
    mapping = dict(mod.get("export_map", {}))
    defined = defined_symbols(objs)
    traps, fatal = [], []
    for ordinal, exp in exports:
        if mapping.get(exp, exp) in defined:
            continue
        (traps if trappable(exp) else fatal).append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap policy: "
                         f"{fatal[:6]}")
    extra_objs = []
    if traps:
        body = ["/* Generated by build_bafl.py: unimplemented genuine export "
                "slots. */\n.section .text\n"]
        for ordinal, exp in traps:
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
        print(f"[{name}] {len(traps)} export slots trapped (no source in tree)")
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name, "trapped": [{"ordinal": o, "name": n} for o, n in traps]},
        indent=1) + "\n")

    if exports:
        pad = OBJ / f"{name}_export_pad.s"
        pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                       ".global _genuine_export_base\n_genuine_export_base:\n"
                       f".space {4 * len(exports)}\n")
        pad_obj = OBJ / f"{name}_export_pad.o"
        compile_one(pad, pad_obj, incs, defines, flags)
        extra_objs.append(pad_obj)

    # A DLL has no process entry point: a `ret` stub so the E32 header's entry
    # offset points at valid code.
    entry_objs = [write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)]
    # One thunk per import slot, in IAT order: the thunk jumps through the PE2
    # slot the loader overwrites with the provider's export address.
    thunks = OBJ / f"{name}_thunks.S"
    body = [THUNK_STUB]
    for sym, _, _ in imports:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(thunks, "".join(body))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = entry_objs + objs + [thunk_obj] + extra_objs

    # -- pass 1: measure .text (IAT slot symbols are ABS, not yet defined) ----
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] \
        + [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (max(text_end(pass1), 0) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots from {len(blocks)} provider(s))")

    # -- final link ----------------------------------------------------------
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4*k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        sym = mapping.get(exp, exp)
        if sym not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF symbol "
                             f"{sym!r} missing; add it to the module export_map")
        target = symbols[sym][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
        targets.append(target)

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, mod["uid2"],
                     mod["uid3"],
                     uid_checksum(KDynamicLibraryUidValue, mod["uid2"],
                                  mod["uid3"]))
    flags_v, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags_v | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<3i", blob, 56, mod.get("heap_min", 4096),
                     mod.get("heap_max", 1048576), mod.get("stack", 8192))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.DLL"
    out.write_bytes(blob)
    print(f"[{name}] imports={len(imports)} exports={len(targets)} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default all)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report undefined symbols only")
    args = ap.parse_args()

    modules = args.module or ["bafl"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    euser = euser_ordinals()
    built, failed = [], []
    for name in modules:
        try:
            out = build_module(name, MODULES[name], euser, args.compile_only)
        except SystemExit as exc:
            print(f"[{name}] FAILED: {exc}", file=sys.stderr)
            failed.append(name)
            continue
        if out:
            r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
            if r.returncode:
                raise SystemExit(f"[{name}] e32read rejected {out}")
            print(f"[{name}] e32read: OK")
            built.append(out)
    for out in built:
        print(f"OK {out} ({out.stat().st_size} bytes)")
    if failed:
        raise SystemExit(f"failed modules: {failed}")


if __name__ == "__main__":
    main()
