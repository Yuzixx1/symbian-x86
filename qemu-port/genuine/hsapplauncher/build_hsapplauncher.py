#!/usr/bin/env python3
"""build_hsapplauncher.py -- build the GENUINE S60 homescreen application
launcher as a PE2 E32 EXE.

The homescreen's on-phone desktop launcher from the unmodified upstream
sources in upstream-symbian/oss.FCL.sf.app.homescreen (read-only), named by
its real MMP:

  homescreenapp/hsapplicationlauncher/group/hsapplicationlauncher.mmp
      TARGET       hsapplicationlauncher.exe
      TARGETTYPE   exe                -> HSAPPLAUNCHER.E32
      UID          0x1000008D 0x20022F36 (SECUREID 0x20022F36)
      SOURCE       hsapplicationlauncher.cpp hsprocessmonitor.cpp
                   hsshutdownmonitor.cpp
      LIBRARY      euser bafl ssmcmn centralrepository cenrepnotifyhandler
      EPOCSTACKSIZE 0x5000  (NOTE: the shared elf2e32.py pipeline hardcodes
                    an 8192-byte stack -- documented genuine_build.py
                    limitation, not per-image configurable)

E32Main is the genuine one (hsapplicationlauncher.cpp): it brings up
CHsLaunch, which starts/restarts hsapplication.exe and monitors it, and
listens for system shutdown through SSM.  This is the visible-desktop
counterpart to the genuine CAMENUSERVER.E32 content server built by
genuine/homescreen/build_homescreen.py.

Dependency handling, exactly as the MMP names it:

  euser, bafl              PE2 imports bound positionally against the
                           genuine eabi .def files (EKA bx86gcc/euseru.def,
                           ossrv .../BAFLu.DEF).
  centralrepository        PE2 imports against the genuine
                           persistentstorage/centralrepository/eabi/
                           CENTRALREPOSITORYU.DEF (CRepository::NewL/Get/Set/
                           NotifyRequest/NotifyCancel); the resident provider
                           image is genuine/build/CENTRALREPOSITORY.DLL.
  cenrepnotifyhandler      The MMP links cenrepnotifhandler.dll, but that
                           package ships NO eabi/bwins .def (group/
                           cenrepnotifhandler.mmp declares no deffile), so
                           there is no ordinal surface to import against.
                           Following the cautils/APMIME compile-in precedent,
                           the unmodified genuine source
                           persistentstorage/centralrepository/
                           cenrepnotifierhandler/src/cenrepnotifyhandler.cpp
                           (public CRepository client API only) is compiled
                           into the image.
  ssmcmn                   MISSING GENUINE SOURCE: the SSM package
                           (systemstatemgmt) is not in this workspace at all
                           -- no sources, no headers, no eabi .def.  Nothing
                           is invented: imports/inc/ssm/ carries substitute
                           headers for exactly the surface the unmodified
                           sources name, with fail-closed bodies in
                           imports/ssm_stubs.cpp (Connect succeeds, state
                           notifications never complete).  A genuine SSM
                           provider replaces these.

Import stubs live ONLY in genuine/hsapplauncher/imports/.  Any undefined
symbol with neither a genuine provider .def entry nor a hand-written body in
imports/ is fatal (the generated-stub fallback is disabled), and the count is
recorded in obj/hsapplauncher_stubs.json.

Usage (from qemu-port/):
  python3 genuine/hsapplauncher/build_hsapplauncher.py
  python3 genuine/hsapplauncher/build_hsapplauncher.py --compile-only
  python3 tools/r1_genuine_hsapplauncher_test.py            # build + verify
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/hsapplauncher
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
UP = REPO / "upstream-symbian"
UPAPP = UP / "oss.FCL.sf.app.homescreen"
UPOS = UP / "oss.FCL.sf.os.ossrv"
UPD = UP / "oss.FCL.sf.os.persistentdata"

COMP = UPAPP / "homescreenapp" / "hsapplicationlauncher"
CR = UPD / "persistentstorage" / "centralrepository"
CRN = CR / "cenrepnotifierhandler"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N provider blocks)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KExecutableImageUidValue, KImageDll,
)

IMPORTS = HERE / "imports"
OBJ = HERE / "obj"
OUT = PORT / "genuine" / "build"

# The MMP's LIBRARY list: euser bafl ssmcmn centralrepository cenrepnotifyhandler.
# ssmcmn has no genuine .def anywhere in the workspace (SSM missing) -- its
# client surface is stubbed in imports/, never imported.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("bafl", UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("centralrepository", CR / "eabi" / "CENTRALREPOSITORYU.DEF"),
]

MODULE = {
    "name": "hsapplauncher",
    "kind": "exe",
    # hsapplicationlauncher.mmp: UID 0x1000008D 0x20022F36,
    # SECUREID 0x20022F36, EPOCSTACKSIZE 0x5000.
    "uid2": 0x1000008D,
    "uid3": 0x20022F36,
    "mmp": COMP / "group" / "hsapplicationlauncher.mmp",
    "srcpath": COMP / "src",
    "sources": [
        "hsapplicationlauncher.cpp", "hsprocessmonitor.cpp",
        "hsshutdownmonitor.cpp",
    ],
    # cenrepnotifyhandler.cpp: genuine source compiled in (no eabi .def ships
    # for cenrepnotifhandler.dll -- see module docstring).  Glue bridges the
    # port's start.S app_main() to the genuine E32Main.
    "extra": [CRN / "src" / "cenrepnotifyhandler.cpp",
              HERE / "hsapplauncher_glue.cpp"],
    "incs": [COMP / "inc", CR / "include", CRN / "inc"],
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# String identities the launcher's own body defines (hsapplicationlauncher.cpp):
# the exe it launches/restarts and the TFindProcess pattern it looks for.
KHS_EXE_NAME_UTF16 = (
    b"h\x00s\x00a\x00p\x00p\x00l\x00i\x00c\x00a\x00t\x00i\x00o\x00n\x00"
    b".\x00e\x00x\x00e\x00")
KHS_PROCESS_FIND_UTF16 = (
    b"#\x00h\x00s\x00a\x00p\x00p\x00l\x00i\x00c\x00a\x00t\x00i\x00o\x00n\x00"
    b"[\x002\x000\x000\x002\x002\x00f\x003\x005\x00]\x00*\x00")


def run(*args, **kw):
    # The harness exports an LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++, which breaks the host cc1plus.  Strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and kw.get("echo", True):
        sys.stderr.write(r.stdout + r.stderr)
    return r


def includes_for():
    incs = list(MODULE["incs"]) + [IMPORTS / "inc"] + list(gb.GENUINE_INCLUDES)
    return incs


def compile_one(src, obj, incs, defines, extra_flags=()):
    cmd = [gb.compiler_for(src)] + list(gb.COMPILE_FLAGS)
    cmd += list(extra_flags)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")


def nm_set(*args):
    r = run("nm", *args)
    out = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if parts:
            out.add(parts[-1])
    return out


def defined_symbols(objs):
    return nm_set("--defined-only", *objs)


def undefined_in(objs):
    return nm_set("-u", *objs)


def provider_exports():
    out = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        out.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return out


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def text_end(elf):
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def _dll_blocks(imports):
    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    return blocks


def build(compile_only=False):
    name = MODULE["name"]
    incs = includes_for()
    defines = list(gb.GENUINE_DEFINES)
    sources = [MODULE["srcpath"] / s for s in MODULE["sources"]] + \
        list(MODULE["extra"]) + sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines,
                    extra_flags=["-include",
                                 str(IMPORTS / "hsapplauncher_prefix.h")])
        objs.append(obj)

    # the port's freestanding startup for EXEs (same shim genuine_build uses)
    for src in (PORT / "user" / "start.S", PORT / "user" / "runtime.c"):
        obj = OBJ / f"{name}_port_{src.stem}.o"
        compile_one(src, obj, incs, defines)
        objs.append(obj)

    undef = undefined_in(objs) - defined_symbols(objs)
    providers = provider_exports()
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}

    imports, stubs = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":                       # libgcc
            continue
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    if compile_only:
        for s in stubs:
            print(f"    stub {s}")
        return None
    if stubs:
        raise SystemExit(
            f"[{name}] {len(stubs)} undefined symbol(s) have neither a "
            f"genuine provider def nor a hand-written body in "
            f"genuine/hsapplauncher/imports/: {stubs[:12]}\n"
            f"Add an explicit stub unit there (the generated-stub fallback "
            f"is disabled).")
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": [], "imports": [
            {"symbol": s, "provider": p, "ordinal": o}
            for s, p, o in imports]}, indent=1) + "\n")

    thunk_body = ["/* Generated by genuine/hsapplauncher/"
                  "build_hsapplauncher.py: PE2 import thunks, one per import "
                  "slot. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    extra_objs = [write_asm(OBJ / f"{name}_thunks.S", "".join(thunk_body))]
    blocks = _dll_blocks(imports)
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    script = HERE / "link_hsapplauncher.ld"
    all_objs = objs + extra_objs

    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")

    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    n_slots = sum(len(o) for _, o in blocks)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({n_slots} slot(s) / {len(blocks)} provider(s))")

    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    # hsapplicationlauncher.cpp defines TInt E32Main() with no extern "C"
    # declaration in scope, so this toolchain emits the Itanium-mangled
    # spelling (the same one-line glue shape genuine/apsexe uses).
    if not ("E32Main" in symbols or "_Z7E32Mainv" in symbols):
        raise SystemExit(f"[{name}] the genuine E32Main symbol is missing "
                         f"from the linked image")
    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=MODULE["uid3"]))
    uid1 = (KDynamicLibraryUidValue if MODULE["kind"] == "dll"
            else KExecutableImageUidValue)
    struct.pack_into("<4I", blob, 0, uid1, MODULE["uid2"], MODULE["uid3"],
                     uid_checksum(uid1, MODULE["uid2"], MODULE["uid3"]))
    flags, = struct.unpack_from("<I", blob, 44)
    if MODULE["kind"] == "dll":
        struct.pack_into("<I", blob, 44, flags | KImageDll)
    else:
        struct.pack_into("<I", blob, 44, flags & ~KImageDll)
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / "HSAPPLAUNCHER.E32"
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT = PORT / "genuine" / "build"
    OUT.mkdir(parents=True, exist_ok=True)
    out = build(args.compile_only)
    if out:
        r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"[hsapplauncher] e32read rejected {out}: "
                             f"{r.stdout}{r.stderr}")
        print("[hsapplauncher] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
