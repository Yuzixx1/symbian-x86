#!/usr/bin/env python3
"""build_featmgrserver.py -- build the GENUINE FEATMGRSERVER.EXE as a PE2 image.

Sources are the unmodified files named by the real MMP
upstream-symbian/oss.FCL.sf.os.persistentdata/featuremgmt/featuremgr/group/
featmgrserver.mmp (read-only, never written):

  TARGET featmgrserver.exe, TARGETTYPE exe, UID 0x10205054 0x10205054,
  VENDORID 0x70000001, CAPABILITY ProtServ ReadDeviceData, SMPSAFE
  SOURCEPATH ../src/serverexe: featmgrpluginhandler.cpp featmgrsession.cpp
                               featmgrserver.cpp featmgrtimer.cpp
                               featmgrfeatureregistry.cpp
                               featmgrfeatureentry.cpp featmgrpatchdata.cpp
                               burstate.cpp swilistener.cpp featmgrstartup.cpp
  SOURCEPATH ../src/shared:    featurecmn.cpp
  USERINCLUDE  ../src/inc ../inc ../src/serverexe
  LIBRARY efsrv.lib estor.lib euser.lib ecom.lib bafl.lib
        (bafl.lib: "required for MBackupOperationObserver")
  no deffile -> the image exports nothing

This is the server half of the Feature Manager pair.  FEATMGR.DLL
(genuine/featmgr) is a pure client: every call becomes an RSessionBase message to
this process, and when this process does not exist CreateSession/StartServer
fail and FeatureSupported returns EFalse -- upstream's fail-closed path.  Building
the server is what makes the genuine client answerable at all.

Fail closed, and honest about it: this image answers from the genuine feature
registry (CFeatMgrFeatureRegistry, which reads the feature data files / plugin
implementations through the genuine ECOM and file-server calls).  There is no
default-say-yes table, no baked-in ROM feature list and no fabricated answer
anywhere in this tree.  If a provider an import needs is absent, the build says
so and the import becomes a recorded port stub (obj/featmgrserver_stubs.json) --
it is never filled with something that merely looks genuine.

Conventions are the proven genuine-source pipeline (tools/genuine_build.py
compile flags/defines and .def parser, a generated casefold include tree,
positional genuine EABI export tables via gb.parse_def, PE2 packing with one
import block per provider via genuine/pack_multi.py, tools/e32read.py
validation), taken from genuine/featmgr (this server's client half: the same
include tree, source list style and per-module manifest) and genuine/ecom (the
EXE shape: no export directory, port app_main -> E32Main trampoline, an
EXE-specific link script).

An EXE gets no export table: featmgrserver.mmp names no deffile, and the kernel
loader rejects an export directory on a non-DLL image
(kernelhwsrv/kernel/eka/variant/e32load.cpp).  So UID1 is KExecutableImageUidValue
and the export slots are left at zero.

Usage (from qemu-port/):
  python3 genuine/featmgrserver/build_featmgrserver.py
  python3 genuine/featmgrserver/build_featmgrserver.py --compile-only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent        # qemu-port/genuine/featmgrserver
PORT = HERE.parent.parent                     # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
FEATMGR = PDATA / "featuremgmt" / "featuremgr"
STORE = PDATA / "persistentstorage" / "store"
APPSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
APPUTILS = APPSRV / "lowlevellibsandfws" / "apputils"
PLUGFW = APPSRV / "lowlevellibsandfws" / "pluginfw" / "Framework"
SACLS = APPSRV / "genericservices" / "systemagent" / "Inc"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
FILESRV = KH / "userlibandfileserver" / "fileserver"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (variant/qemu_variant.h)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser, KExecutableImageUidValue,
)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- casefold include tree ---------------------------------------------------
# Linux g++ include lookup is case-sensitive while the genuine sources spell
# Epoc32 headers in their original mixed case (<s32file.h> for S32FILE.H, ...),
# so the tree carries every spelling by aliasing the real headers, plus the
# component subdirectory the <featmgr/...> and <ecom/...> published includes
# live in (on a device those are epoc32/include/featmgr and .../ecom).
CASEFOLD_DIRS = {
    # featmgr.mmp USERINCLUDE ../src/inc ../inc ../src/serverexe
    "": [FEATMGR / "inc", FEATMGR / "src" / "inc",
         FEATMGR / "src" / "serverexe",
         STORE / "INC",           # S32FILE.H/S32STRM.H/S32STOR.H (estor.lib)
         APPUTILS / "inc",        # babackup.h (bafl.lib), Babitflags.h
         FILESRV / "inc",         # f32file.h (efsrv.lib)
         SACLS],                  # sacls.h
    # <featmgr/featurecmn.h>, <featmgr/featureinfoplugin.h>
    "featmgr": [FEATMGR / "inc"],
    # <ecom/ecom.h> (ecom.lib: REComSession, feature info plugins)
    "ecom": [PLUGFW / "inc"],
}

INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<">]+)[>"]')

# --- module, one per MMP -----------------------------------------------------
MODULES = {
    # featuremgmt/featuremgr/group/featmgrserver.mmp
    "featmgrserver": {
        "kind": "exe",
        "uid2": 0x10205054, "uid3": 0x10205054,   # MMP: "just use same UID"
        "mmp": FEATMGR / "group" / "featmgrserver.mmp",
        "def": None,                              # EXE: the loader rejects exports
        "sources": [FEATMGR / "src" / "serverexe" / n for n in (
            "featmgrpluginhandler.cpp", "featmgrsession.cpp",
            "featmgrserver.cpp", "featmgrtimer.cpp",
            "featmgrfeatureregistry.cpp", "featmgrfeatureentry.cpp",
            "featmgrpatchdata.cpp", "burstate.cpp", "swilistener.cpp",
            "featmgrstartup.cpp",
        )] + [FEATMGR / "src" / "shared" / "featurecmn.cpp"],
        # Port glue: the freeing delete that pairs with the genuine
        # User::AllocZL allocator (EUSER exports no operator delete), and the
        # app_main -> E32Main trampoline this port's loader enters through.
        "glue": [IMPORTS / "port_shims.cpp", HERE / "port_entry.cpp"],
        "incs": [FEATMGR / "src" / "inc", FEATMGR / "inc",
                 FEATMGR / "src" / "serverexe"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order, each with the genuine EABI def its own
# build exported from.  These are exactly featmgrserver.mmp's LIBRARY lines:
#   efsrv.lib estor.lib euser.lib ecom.lib bafl.lib
# An import resolves to a provider only when that provider's genuine image is
# resident in genuine/build/ (EUSER is the prebuilt resident image and is always
# bound); otherwise the build says so and the symbol becomes a recorded port
# stub -- never an invented export.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", FILESRV / "eabi" / "efsrvu.def"),
    ("estor", STORE / "eabi" / "estor3.def"),
    ("ecom", PLUGFW / "eabi" / "EComu.def"),
    ("bafl", APPUTILS / "eabi" / "BAFLu.DEF"),
]
ALWAYS_RESIDENT = {"euser"}

THUNK_HEADER = """\
/* Generated by build_featmgrserver.py: PE2 import thunks (one per import slot).
   Each thunk is called normally (R_386_PC32) and jumps through its IAT slot
   (R_386_32 against an SHN_ABS symbol), which the kernel loader overwrites
   with the provider's real export address. */
.section .text
"""


# --- shell helpers -----------------------------------------------------------
def run(*args):
    # The harness exports LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++, which breaks the host cc1plus/as; strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def compile_one(src, obj, incs, defines, flags):
    if src.suffix in (".S", ".s"):
        cmd = ["gcc", "-m32", "-c", str(src), "-o", str(obj)]
    else:
        cmd = [gb.compiler_for(src)] + flags
        cmd += [f"-I{i}" for i in incs if i]
        cmd += [f"-D{d}" for d in defines]
        cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")
    return obj


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def nm_set(*args):
    r = run("nm", *args)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def elf_symbols(blob):
    """Minimal ELF32-i386 symbol table reader: {name: (value, shndx)}."""
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:
                       sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, info, _, shndx = \
                struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                               "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def text_end(elf):
    blob = elf.read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections
                if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def build_include_tree(sources):
    """Recreate the epoc32/include layout as an exact-case + alias symlink
    tree, then add an alias for every #include spelling the sources use."""
    (IMPORTS / "inc").mkdir(parents=True, exist_ok=True)
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if srcdir.is_dir():
                files += [f for f in srcdir.iterdir() if f.is_file()]
        for f in files:
            for alias in (f.name, f.name.lower(), f.name.upper(),
                          f.stem + f.suffix.lower(),
                          f.stem.lower() + f.suffix,
                          f.stem.upper() + f.suffix.upper(),
                          f.stem[0].lower() + f.stem[1:] + f.suffix,
                          f.stem[0].upper() + f.stem[1:] + f.suffix):
                link = d / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())
        byfold = {}
        for f in files:
            if (d / f.name).is_file() or (d / f.name).is_symlink():
                byfold.setdefault(f.name.lower(), d / f.name)
        scan = list(files) + [s for s in sources if s.exists()]
        for f in scan:
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            for m in INCLUDE_RE.finditer(text):
                inc = m.group(1)
                if "/" in inc or (d / inc).exists():
                    continue
                link = byfold.get(inc.lower())
                if link is not None:
                    alias = d / inc
                    if not alias.exists() and not alias.is_symlink():
                        alias.symlink_to(link.resolve())


def provider_exports(name):
    """[(key, {mangled name: 1-based ordinal})] for every bindable provider.

    A provider is bindable when its genuine EABI .def exists in the workspace
    AND (it is always-resident, i.e. EUSER) or its genuine image is resident in
    genuine/build/.  Anything else falls through to the port stubs."""
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        if key not in ALWAYS_RESIDENT and \
                not (OUT / f"{key.upper()}.DLL").exists():
            print(f"warning: provider {key} not resident in {OUT} "
                  f"(no {key.upper()}.DLL): its imports become port stubs")
            continue
        if key == name:
            continue
        tables.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return tables


def stub_body(module, symbols):
    body = [f"/* Generated by build_featmgrserver.py: zero-returning port stubs "
            f"for {module}.  These are genuine *imports* of the upstream source "
            f"whose provider image does not exist in this workspace yet, never "
            f"exports and never feature data.  Manifest: "
            f"obj/{module}_stubs.json. */\n"
            f".section .text\n"]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    return "".join(body)


def build_module(name, mod, compile_only=False):
    incs = [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
           [IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES)
    flags = list(gb.COMPILE_FLAGS)
    for src in mod["sources"] + mod.get("glue", []):
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")
    objs = []
    for i, src in enumerate(mod["sources"] + mod.get("glue", [])):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        objs.append(compile_one(src, obj, incs, defines, flags))

    # --- link-time startup: an EXE enters through the port loader -----------
    for src in (PORT / "user" / "start.S", PORT / "user" / "runtime.c"):
        objs.append(compile_one(src, OBJ / f"{name}_port_{src.stem}.o",
                                incs, defines, flags))

    undef = nm_set("-u", *[str(o) for o in objs]) - \
        nm_set("--defined-only", *[str(o) for o in objs]) - {"__divdi3"}
    providers = provider_exports(name)
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, stubs = [], []
    for sym in sorted(undef):
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], 999), i[0]))
    if len({p for _, p, _ in imports}) > K_MAX_IMPORT_DLLS:
        raise SystemExit(f"[{name}] more than K_MAX_IMPORT_DLLS="
                         f"{K_MAX_IMPORT_DLLS} provider blocks")
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    for s in stubs:
        print(f"    stub {s}")
    (OBJ / f"{name}_unknown.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")
    # Full manifest the contract test re-derives: every import slot with the
    # provider and the ordinal the genuine EABI .def gives that symbol.
    (OBJ / f"{name}_imports.json").write_text(json.dumps(
        {"module": name,
         "imports": [{"symbol": s, "provider": p, "ordinal": o}
                     for s, p, o in imports]}, indent=1) + "\n")
    if compile_only:
        return None
    return link_and_pack(name, mod, objs, imports, stubs)


def link_and_pack(name, mod, objs, imports, stubs):
    if mod["def"]:
        # Every genuine EXE image in this port has no deffile; an export table
        # here would be rejected by the kernel loader, so refuse loudly rather
        # than emit one.
        raise SystemExit(f"[{name}] TARGETTYPE exe with a deffile: the loader "
                         f"rejects exports on a non-DLL image")

    if stubs:
        stubs_file = IMPORTS / f"{name}_stubs.S"
        stubs_file.write_text(stub_body(name, sorted(stubs)))
        extra_objs = [write_asm(stubs_file, stubs_file.read_text())]
    else:
        # Stale from an earlier build where a provider was not resident; it is
        # not linked any more, so leaving it would be misleading residue.
        for stale in (IMPORTS / f"{name}_stubs.S",
                      IMPORTS / f"{name}_stubs.o"):
            if stale.exists():
                stale.unlink()
        extra_objs = []
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")

    thunks = OBJ / f"{name}_thunks.S"
    body = [THUNK_HEADER]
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

    script = HERE / "link_exe_featmgrserver.ld"
    all_objs = objs + [thunk_obj] + extra_objs

    # -- pass 1: measure .text (IAT slot symbols are ABS, not yet defined) ----
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (max(text_end(pass1), 0) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots / {len(blocks)} provider(s))")

    # -- pass 2: real link with the IAT symbols bound -------------------------
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KExecutableImageUidValue, mod["uid2"],
                     mod["uid3"],
                     uid_checksum(KExecutableImageUidValue, mod["uid2"],
                                  mod["uid3"]))
    # No epocstacksize/epocheapsize in featmgrserver.mmp: keep the E32 defaults
    # (4096 / 1048576 / 8192), exactly as pack_multi stamps them.
    symbols = elf_symbols(elf.read_bytes())
    print(f"[{name}] imports={len(imports)} exports=0 iat={iat_start:#x}")
    for sym, provider, ordinal in imports:
        print(f"  import {symbols[sym][0] - CODE_BASE:#06x} {provider} "
              f"@{ordinal} {sym}")
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.EXE"
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default all)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    modules = args.module or ["featmgrserver"]
    OBJ.mkdir(parents=True, exist_ok=True)
    IMPORTS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    all_sources = [s for m in MODULES.values()
                   for s in m["sources"] + m.get("glue", [])]
    build_include_tree(all_sources)

    built, failed = [], []
    for name in modules:
        try:
            out = build_module(name, MODULES[name], args.compile_only)
        except SystemExit as exc:
            print(f"[{name}] FAILED: {exc}", file=sys.stderr)
            failed.append(name)
            continue
        if out:
            if run(sys.executable, TOOLS / "e32read.py", out,
                   "--quiet").returncode:
                raise SystemExit(f"[{name}] e32read rejected {out}")
            print(f"[{name}] e32read: OK")
            built.append(out)
    for out in built:
        print(f"OK {out} ({out.stat().st_size} bytes)")
    if failed:
        raise SystemExit(f"failed modules: {failed}")


if __name__ == "__main__":
    main()
