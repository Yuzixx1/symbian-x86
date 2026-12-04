#!/usr/bin/env python3
"""build_centralrepo.py -- build the GENUINE CENTRALREPOSITORY client + server.

Sources are the unmodified files named by the real MMPs in
upstream-symbian/oss.FCL.sf.os.persistentdata/persistentstorage/
centralrepository (read-only, never written):

  cenrepcli.mmp   target centralrepository.dll, UID 0x1000008D/0x101FBC70,
                  sourcepath ../cenrepcli
                  2 sources: centralrepository.cpp clirep.cpp
                  exports: eabi/CENTRALREPOSITORYU.DEF (86 entries,
                  34 typeinfo/vtable/ABSENT slots -> trapped)

  cenrepsrv.mmp   target centralrepositorysrv.exe, UID 0/0x10202BE9,
                  sourcepath ../cenrepsrv (13 sources) + ../common/src
                  (5 sources: datatype inifile cregen heaprepos panic),
                  EPOCFIXEDPROCESS, EPOCHEAPSIZE 0x1000 0x200000

Output: genuine/build/CENTRALREPOSITORY.DLL and
genuine/build/CENTRALREPOSITORYSRV.E32.  This is the genuine Central
Repository client API (CRepository) and its server that the substitute
stub in genuine/bafl/imports/centralrepository_stub.cpp only stand in for;
wiring CENTRALREPOSITORY.DLL in as an external provider for BAFL belongs
to that owner (drop the stub, add a `centralrepository` provider block) --
nothing outside genuine/centralrepo/ and tools/r1_genuine_centralrepo_test.py
is touched.

Conventions (compile flags, define set, casefold include tree, two-pass
exports+imports link, PE2 packing, e32read validation) come from
tools/genuine_build.py and genuine/bafl/build_bafl.py; PE2 packing with N
provider blocks is genuine/pack_multi.py.

Provider DLLs (real PE2 import blocks, genuine .def ordinal order):
  euser  kernelhwsrv/kernel/eka/bx86gcc/euseru.def
  efsrv  kernelhwsrv/userlibandfileserver/fileserver/eabi/efsrvu.def
  estor  persistentdata/persistentstorage/store/eabi/estor3.def
         (genuine/build/ESTOR.DLL -- CDirectFileStore for backup/restore)

Libraries the MMPs name that no genuine image in this tree provides
(charconv, bafl, bsulinifile, abclient, estlib, sysutil) are supplied as
declaration-only stub headers under imports/inc and small returning-stub
objects under imports/*.cpp -- link glue only, exactly the precedent of
genuine/ecom/imports/.  The client DLL links ONLY euser: it is 100%
genuine source with zero stubs.

Usage (from qemu-port/):
  python3 genuine/centralrepo/build_centralrepo.py
  python3 genuine/centralrepo/build_centralrepo.py --module centralrepository
  python3 genuine/centralrepo/build_centralrepo.py --compile-only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/centralrepo
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
CR = UP / "persistentstorage" / "centralrepository"
APPUTILS = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
            "lowlevellibsandfws" / "apputils")
CHARCONVFW = (REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" /
              "charconvfw" / "charconv_fw" / "inc")
BACKUPCLI = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
             "genericservices" / "activebackupclient" / "inc")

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

# --- casefold include tree --------------------------------------------------
# The genuine sources spell includes case-insensitively (<e32std.h>,
# <s32file.h>, <connect/abclient.h>) exactly as the other genuine builds
# handle; the epoc32/include layout is reconstructed as a symlink tree
# (generated, never committed).  <bafl/sysutil.h> has no upstream source in
# this workspace (BAFL lives only as its clone's inc/, without sysutil.h), so
# a declaration-only stub header is generated into imports/inc.
CASEFOLD_DIRS = {
    "": [EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
         KH / "userlibandfileserver" / "fileserver" / "inc",
         PORT / "build" / "export", PORT / "inc",
         CR / "include", CR / "common" / "inc", CR / "cenrepsrv",
         IMPORTS / "inc",
         UP / "persistentstorage" / "store" / "INC",
         UP / "persistentstorage" / "store" / "inc",
         CHARCONVFW,
         APPUTILS / "inc",
         (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
          "genericservices" / "systemagent" / "Inc")],
    "connect": [BACKUPCLI],
    "bsul": [APPUTILS / "bsul" / "inc"],
}

MODULES = {
    # cenrepcli.mmp -- the client API library
    "centralrepository": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x101FBC70,
        "def": CR / "eabi" / "CENTRALREPOSITORYU.DEF",
        "srcsets": [
            (CR / "cenrepcli", ["centralrepository.cpp", "clirep.cpp"]),
        ],
        "defines": [],
    },
    # cenrepsrv.mmp -- the server process
    "centralrepositorysrv": {
        "kind": "exe",
        "uid2": 0, "uid3": 0x10202BE9,
        "heap_min": 0x1000, "heap_max": 0x200000,
        "def": None,                    # EXE: no export .def in the MMP
        "srcsets": [
            (CR / "cenrepsrv", ["backup.cpp", "cachemgr.cpp",
                                "clientrequest.cpp", "install.cpp",
                                "main.cpp", "obsrvr_noc.cpp", "rstrepos.cpp",
                                "sessmgr.cpp", "sessnotf.cpp", "shrepos.cpp",
                                "srvrepos_noc.cpp",
                                "srvsubsess.cpp"]),
            # srvres.cpp and srvsess.cpp come from the port-local copies in
            # patched/: srvres.cpp because the single-volume port has no Z:
            # ROM drive, so the ROM cenrep directory is built from the system
            # drive (C:); srvsess.cpp because it carries the observation-only
            # [CENREPTRACE] per-message trace (dispatch result + completion
            # flag, plus the NULL-subsession branch) used to find which CENREP
            # request goes unanswered. The upstream files stay untouched
            # (read-only).
            (HERE / "patched", ["srvres.cpp", "srvsess.cpp"]),
            # common/src: the ini-file parser and friends, compiled into the
            # server per cenrepsrv.mmp
            (CR / "common" / "src", ["datatype.cpp", "inifile.cpp",
                                     "cregen.cpp", "heaprepos.cpp",
                                     "panic.cpp"]),
        ],
        "defines": ["SYMBIAN_CENTREP_PMA_TEST"],
        "stub_libs": True,
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  Each entry maps a provider key to the
# genuine .def whose ordinal order that provider's export directory uses; the
# landed N-DLL loader binds a slot from the provider its import block names.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("estor", UP / "persistentstorage" / "store" / "eabi" / "estor3.def"),
]

# Genuine export slots with no implementing source in this build.  Keeping
# the slot (trapped) preserves every later ordinal: with -fno-rtti the
# typeinfo/vtable objects the .def lists are emitted by RVCT but not by this
# toolchain, and the ABSENT-marked entries (CClientRepository, the command
# classes, CreateSemaphore, SetGetParameters) are .def placeholders for
# exports the genuine build itself does not emit.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI", "_ZTS",               # typeinfo objects
    "_ZTV",                       # vtables
)


def absent_def_names(deff):
    """Names the genuine .def marks ABSENT (reserved ordinal, no export
    emitted by the genuine build itself)."""
    out = set()
    for line in Path(deff).read_text(encoding="utf-8", errors="ignore").splitlines():
        if "ABSENT" in line and "@" in line:
            out.add(line.split("@")[0].strip())
    return out


def trappable(symbol):
    return symbol.startswith(NO_SOURCE_TRAP_PREFIXES)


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
    elif src.suffix == ".c":
        r = run("gcc", "-m32", "-c", str(src), "-o", str(obj))
    else:
        cmd = ["g++"] + flags
        cmd += [f"-I{i}" for i in incs]
        cmd += [f"-D{d}" for d in defines]
        cmd += ["-c", str(src), "-o", str(obj)]
        r = run(*cmd)
    if r.returncode:
        raise SystemExit(f"compile failed: {src}")
    return obj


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
/* Generated by build_centralrepo.py: image entry stub.  A DLL's real work is
   done on demand from its exported functions. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_centralrepo.py: PE2 import thunks (one per import
   slot). */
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
    # imports/: port_shims.cpp (operator new/delete, Dll::Tls,
    # E32MissingExportTrap) goes into every image; the stub libraries only
    # into the server, which is the module whose MMPs name those libraries;
    # port_entry.cpp (app_main -> E32Main) only into the server EXE.
    for p in sorted(IMPORTS.glob("*.cpp")):
        if p.name == "port_entry.cpp" and mod["kind"] != "exe":
            continue
        if p.name in ("stub_libs.cpp", "charconv_stub.cpp") and \
                not mod.get("stub_libs"):
            continue
        sources.append(p)
    return sources


def provider_exports():
    """[(key, {mangled name: 1-based ordinal})] for every importable provider."""
    out = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        out.append((key, {name: ordinal for ordinal, name in gb.parse_def(deff)}))
    return out


def build_module(name, mod, providers, compile_only=False):
    incs = [INC_GEN] + list(mod.get("incs", [])) + list(gb.GENUINE_INCLUDES) + \
        [CR / "include", CR / "common" / "inc", CR / "cenrepsrv",
         IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    # -fpermissive + -std=gnu++14: genuine headers (common/inc/datatype.h:30)
    # narrow {0xCCCCCC00} into a TInt32 aggregate, and TServerSetting's
    # operator== returns TInt (Symbian style) which C++20 would rewrite -- the
    # reference RVCT build predates both rules; the F32 build manifest records
    # -fpermissive for the same reason.
    flags = list(gb.COMPILE_FLAGS) + ["-fpermissive", "-std=gnu++14"]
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
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports, unknown = [], []
    for sym in sorted(undef):
        for key, table in providers:
            if key != name and sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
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
    exports = gb.parse_def(mod["def"]) if mod.get("def") else []
    absent = absent_def_names(mod["def"]) if mod.get("def") else set()
    defined = defined_symbols(objs)
    traps, fatal = [], []
    for ordinal, exp in exports:
        if exp in defined:
            continue
        (traps if trappable(exp) or exp in absent else fatal).append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap policy: "
                         f"{fatal[:6]}")
    extra_objs = []
    if traps:
        body = ["/* Generated by build_centralrepo.py: unimplemented genuine "
                "export slots. */\n.section .text\n"]
        for ordinal, exp in traps:
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
        print(f"[{name}] {len(traps)} export slots trapped (typeinfo/vtables "
              f"and ABSENT .def entries)")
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

    # DLL: `ret` entry stub so the E32 header's entry offset points at valid
    # code.  EXE: the port loader enters through qemu-port/user/start.S which
    # calls app_main(); imports/port_entry.cpp trampolines it to E32Main.
    if mod["kind"] == "dll":
        entry_objs = [write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)]
    else:
        entry_objs = []
        for src in (PORT / "user" / "start.S", PORT / "user" / "runtime.c"):
            obj = OBJ / f"{name}_port_{src.stem}.o"
            compile_one(src, obj, incs, defines,
                        ["-m32", "-march=i486", "-ffreestanding", "-w"])
            entry_objs.append(obj)
        # imports/port_entry.cpp (app_main -> E32Main) is compiled with the
        # other imports/*.cpp below; nothing to add here.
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

    script = (HERE / "link_exe_centralrepo.ld" if mod["kind"] == "exe"
              else gb.LINK_SCRIPTS["dll"])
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
    targets, export_dir_off = [], None
    for ordinal, exp in exports:
        if exp not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF symbol "
                             f"{exp!r} missing")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
        targets.append(target)
    if exports:
        export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
        if export_dir_off + 4 * len(targets) > iat_start:
            raise SystemExit(f"[{name}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    uid1 = KDynamicLibraryUidValue if mod["kind"] == "dll" else 0x1000007A
    struct.pack_into("<4I", blob, 0, uid1, mod["uid2"], mod["uid3"],
                     uid_checksum(uid1, mod["uid2"], mod["uid3"]))
    flags_v, = struct.unpack_from("<I", blob, 44)
    if mod["kind"] == "dll":
        struct.pack_into("<I", blob, 44, flags_v | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    if targets:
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

    ext = ".DLL" if mod["kind"] == "dll" else ".E32"
    out = OUT / (name.upper() + ext)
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

    modules = args.module or ["centralrepository", "centralrepositorysrv"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    providers = provider_exports()
    built, failed = [], []
    for name in modules:
        try:
            out = build_module(name, MODULES[name], providers, args.compile_only)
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
