#!/usr/bin/env python3
"""build_baksrv.py -- build the GENUINE BAFL backup-server pair as PE2 E32
images: BAKSRV.DLL (the server library) and BAKSRVS.EXE (the server process).

Sources are the unmodified files named by the real MMPs in READ-ONLY upstream
trees (never written):

  oss.FCL.sf.os.ossrv/lowlevellibsandfws/apputils/group/Baksrv.mmp
      target baksrv.dll, TARGETTYPE dll, UID 0x1000008D 0x10004901,
      CAPABILITY TrustedUI ProtServ, deffile baksrv2.def,
      SOURCEPATH ../src: Baksrv.cpp patchdata.cpp ClientMessageSchema.cpp
      LIBRARY euser.lib bafl.lib bsul.lib
  oss.FCL.sf.os.ossrv/lowlevellibsandfws/apputils/group/Baksrvs.mmp
      target baksrvs.exe, TARGETTYPE exe, UID 0x1000008D 0x10004900,
      CAPABILITY ProtServ, EPOCSTACKSIZE 0x5000, no deffile,
      SOURCEPATH ../src: Baksrvs.cpp, LIBRARY euser.lib baksrv.lib

bsul.lib is not shipped as a separate image here: its two genuine sources
(bsul/src/clientmessage.cpp + ccacheddriveinfo.cpp, named by
bsul/group/bsul.mmp) are compiled INTO BAKSRV.DLL, the same precedent
genuine/ecom (ECOMSERVER.E32 compiles ccacheddriveinfo.cpp in) and
genuine/bafl (BAFL compiles the store USTRM sources in) already set.  Nothing
bsul defines is exported from BAKSRV.DLL: baksrv2.def names no bsul symbol.

Why this pair exists: FeatMgrServer.exe (genuine/featmgrserver) dies at
featmgrserver.cpp:82 `CBaBackupSessionWrapper::NewL()` because
apputils/src/babackup.cpp:63-83 Connect() CreateSession("!BackupServer")
fails and StartServer() RProcess::Create("baksrvs") returns KErrNotFound for
an unstaged image; the leave kills the Feature Manager server and every
FeatureSupported answer then fails closed.  Baksrvs.cpp RunServerL publishes
the "!BackupServer" thread name, then constructs CBaBackupServer (in-process
when no "Wserv" thread is found) or loads eikbackupsrv.dll (the window-server
variant, staged by genuine/uikon's eikbackupsrv module when a "Wserv" thread
IS found -- this port's window server names its thread exactly that).

Port glue is only: imports/port_shims.cpp (the freeing operator delete
family EUSER does not export, plus E32MissingExportTrap for the .def's
typeinfo slots), port_entry.cpp (app_main -> the genuine E32Main trampoline)
and the port loader startup (user/start.S + user/runtime.c) -- the same
shape as genuine/featmgrserver.  No server behaviour is reimplemented.

Conventions (compile flags, define set, casefold include tree, positional
EABI export tables, PE2 packing with one import block per provider, e32read
validation) come from tools/genuine_build.py, genuine/pack_multi.py and the
proven genuine/bafl (DLL with exports+imports) and genuine/featmgrserver
(EXE) pipelines.

Usage (from qemu-port/):
  python3 genuine/baksrv/build_baksrv.py            # baksrv then baksrvs
  python3 genuine/baksrv/build_baksrv.py --compile-only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/baksrv
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

OSS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
APPUTILS = OSS / "lowlevellibsandfws" / "apputils"
BSUL = APPUTILS / "bsul"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
WSERV = GRAPH / "windowing" / "windowserver"
GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
BITGDI = GRAPH / "graphicsdeviceinterface" / "bitgdi"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
SCREENDRIVER = GRAPH / "graphicsdeviceinterface" / "screendriver"
COMMONGFX = GRAPH / "graphicsutils" / "commongraphicsheaders" / "inc"
SG = GRAPH / "graphicsresourceservices" / "graphicsresourceinterface" / "inc"
SGR = GRAPH / "graphicsresourceservices" / "graphicsresource" / "inc"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
FILESRV = KH / "userlibandfileserver" / "fileserver"
HAL = KH / "halservices" / "hal"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KExecutableImageUidValue, KImageDll,
)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (variant/qemu_variant.h)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# Genuine sources spell includes case-insensitively (<Baksrvs.h>,
# <bafl/backup_std.h>, <bsul/clientmessage.h>, <w32std.h>) exactly as the
# sibling builds handle them; the epoc32/include layout is reconstructed as a
# symlink tree (generated, never committed).  The w32std.h chain (Baksrvs.cpp
# needs KWSERVThreadName) resolves against the same graphics include set
# genuine/wserv compiles with.
CASEFOLD_DIRS = {
    "": [APPUTILS / "inc", APPUTILS / "src", BSUL / "inc",
         EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
         EKA / "euser" / "maths",
         FILESRV / "inc",                   # f32file.h (efsrv.lib)
         HAL / "inc",
         WSERV / "inc", WSERV / "inc" / "Graphics",
         GDI / "inc", BITGDI / "inc", FBS / "inc", FBS / "sfbs",
         SCREENDRIVER / "inc", COMMONGFX, SG, SGR,
         # FNTSTORE.H (the w32std.h chain, resolved from the genuine
         # fontstore tree the same way genuine/gdi's casefold does)
         REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" /
         "fontservices" / "fontstore" / "inc",
         # S32STD.H/S32STRM.H/... (gdi.h's store chain, the same genuine
         # pins the uikon build keeps)
         REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
         "persistentstorage" / "store" / "INC",
         IMPORTS / "inc"],
    # <bafl/backup_std.h> (babackup.h chain)
    "bafl": [APPUTILS / "inc", IMPORTS / "inc"],
    # <bsul/clientmessage.h>, <bsul/ccacheddriveinfo.h>
    "bsul": [BSUL / "inc"],
    # <graphics/windowserverconstants.h>, <graphics/openfontconstants.h>,
    # <graphics/bitmapuid.h> (w32std.h/openfont.h/bitmap.h chain)
    "graphics": [WSERV / "inc" / "Graphics", SG, SGR, FBS / "inc",
                 REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" /
                 "fontservices" / "fontstore" / "inc"],
    # <graphics/gdi/glyphsample.h> (gdi.h chain)
    "graphics/gdi": [GDI / "inc"],
    # <ecom/ecom.h> (openfont.h chain, the same published include the
    # featmgrserver build resolves)
    "ecom": [OSS / "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc"],
    # <bitgdi/bitgcextradata.h> (bitstd.h chain)
    "bitgdi": [BITGDI / "inc"],
}

INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<">]+)[>"]')

# --- modules, one per MMP ----------------------------------------------------
MODULES = {
    # apputils/group/Baksrv.mmp -> baksrv.dll
    "baksrv": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x10004901,
        "def": APPUTILS / "eabi" / "baksrv2u.def",
        "mmp": APPUTILS / "group" / "Baksrv.mmp",
        "sources": [APPUTILS / "src" / n for n in (
            "Baksrv.cpp", "patchdata.cpp", "ClientMessageSchema.cpp",
        )] + [BSUL / "src" / n for n in (
            # bsul.lib, compiled into this image (the genuine/ecom precedent:
            # ECOMSERVER compiles ccacheddriveinfo.cpp in).  bsul.mmp's own
            # source list, nothing else.
            "clientmessage.cpp", "ccacheddriveinfo.cpp",
        )],
        "glue": [IMPORTS / "port_shims.cpp", IMPORTS / "dll_tls.cpp"],
        "incs": [APPUTILS / "inc", APPUTILS / "src", BSUL / "inc"],
    },
    # apputils/group/Baksrvs.mmp -> baksrvs.exe
    "baksrvs": {
        "kind": "exe",
        "uid2": 0x1000008D, "uid3": 0x10004900,
        "def": None,                      # EXE: the loader rejects exports
        "mmp": APPUTILS / "group" / "Baksrvs.mmp",
        "sources": [APPUTILS / "src" / "Baksrvs.cpp"],
        # Port glue: the app_main -> E32Main trampoline this port's loader
        # enters through, and the freeing-delete family.
        "glue": [HERE / "port_entry.cpp", IMPORTS / "port_shims.cpp"],
        "incs": [APPUTILS / "inc", APPUTILS / "src", BSUL / "inc",
                 WSERV / "inc"],
        # Baksrvs.mmp EPOCSTACKSIZE 0x5000.
        "stack": 0x5000,
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  These are exactly the MMPs' LIBRARY
# lines (baksrv: euser bafl bsul; baksrvs: euser baksrv), with bsul compiled
# into baksrv.dll above and baksrv resolved against the BAKSRV.DLL this build
# itself produces.  An import resolves to a provider only when its genuine
# image is resident in genuine/build/ (EUSER is the prebuilt resident image);
# otherwise the build fails loudly -- it never silently demotes a genuine
# binding to a stub.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("bafl", APPUTILS / "eabi" / "BAFLu.DEF"),
    ("efsrv", FILESRV / "eabi" / "efsrvu.def"),
    ("baksrv", APPUTILS / "eabi" / "baksrv2u.def"),
]
ALWAYS_RESIDENT = {"euser"}

# Genuine export slots with no implementing source in this build.  Keeping the
# slot (trapped) preserves every later ordinal: with -fno-rtti the typeinfo
# objects the .def lists are emitted by RVCT but not by this toolchain, and
# baksrv2u.def's ABSENT entries (36-39) have no source by the def's own
# admission.  Calling one panics with its .def ordinal.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI",       # typeinfo objects
    "_ZTV",       # vtables
)

THUNK_HEADER = """\
/* Generated by build_baksrv.py: PE2 import thunks (one per import slot).
   Each thunk is called normally (R_386_PC32) and jumps through its IAT slot
   (R_386_32 against an SHN_ABS symbol), which the kernel loader overwrites
   with the provider's real export address. */
.section .text
"""

ENTRY_STUB = """
/* Generated by build_baksrv.py: DLL entry stub.  A DLL's real work is done
   on demand from its exported functions. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""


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
    AND (it is always-resident, i.e. EUSER) or its genuine image is resident
    in genuine/build/.  Anything else is a hard error: silently stubbing a
    genuine binding would read exactly like 'the library is absent'."""
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        if key == name:
            continue        # this module's own exports are never its imports
        if key not in ALWAYS_RESIDENT and \
                not (OUT / f"{key.upper()}.DLL").exists():
            raise SystemExit(
                f"provider {key} not resident in {OUT} "
                f"(no {key.upper()}.DLL): build it first")
        tables.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return tables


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

    if mod["kind"] == "exe":
        # Link-time startup: an EXE enters through the port loader
        # (user/start.S -> app_main -> process_exit).
        for src in (PORT / "user" / "start.S", PORT / "user" / "runtime.c"):
            objs.append(compile_one(src, OBJ / f"{name}_port_{src.stem}.o",
                                    incs, defines, flags))

    undef = nm_set("-u", *[str(o) for o in objs]) - \
        nm_set("--defined-only", *[str(o) for o in objs]) - {"__divdi3"}
    providers = provider_exports(name)
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, missing = [], []
    for sym in sorted(undef):
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            missing.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], 999), i[0]))
    if len({p for _, p, _ in imports}) > K_MAX_IMPORT_DLLS:
        raise SystemExit(f"[{name}] more than K_MAX_IMPORT_DLLS="
                         f"{K_MAX_IMPORT_DLLS} provider blocks")
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"unresolved={len(missing)}")
    for s in missing:
        print(f"    unresolved {s}")
    (OBJ / f"{name}_unknown.json").write_text(json.dumps(
        {"module": name, "unresolved": sorted(missing)}, indent=1) + "\n")
    (OBJ / f"{name}_imports.json").write_text(json.dumps(
        {"module": name,
         "imports": [{"symbol": s, "provider": p, "ordinal": o}
                     for s, p, o in imports]}, indent=1) + "\n")
    if compile_only:
        return None
    if missing:
        raise SystemExit(f"[{name}] unresolved symbols with no provider: "
                         f"{missing[:8]}")
    if mod["kind"] == "exe":
        return link_and_pack_exe(name, mod, objs, imports)
    return link_and_pack_dll(name, mod, objs, imports)


def link_and_pack_dll(name, mod, objs, imports):
    exports = gb.parse_def(mod["def"])
    defined = nm_set("--defined-only", *[str(o) for o in objs])
    traps, fatal = [], []
    for ordinal, exp in exports:
        if exp in defined:
            continue
        (traps if exp.startswith(NO_SOURCE_TRAP_PREFIXES) else fatal)\
            .append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap "
                         f"policy: {fatal[:6]}")

    extra_objs = []
    if traps:
        body = [f"/* Generated by build_baksrv.py: unimplemented genuine "
                f"export slots (kept at their genuine ordinal). */\n"
                f".section .text\n"]
        for ordinal, exp in traps:
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
        print(f"[{name}] {len(traps)} export slot(s) trapped (no source in "
              f"tree)")
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name,
         "trapped": [{"ordinal": o, "name": n} for o, n in traps]},
        indent=1) + "\n")

    # The export directory: a pad in .genuine_exp sized for every ordinal.
    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    compile_one(pad, pad_obj, [], [], flags=list(gb.COMPILE_FLAGS))
    extra_objs.append(pad_obj)

    entry_obj = write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)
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

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = [entry_obj] + objs + [thunk_obj] + extra_objs

    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (max(text_end(pass1), 0) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots / {len(blocks)} provider(s))")

    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        if exp not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF "
                             f"symbol missing")
        target = symbols[exp][0] - CODE_BASE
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
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.DLL"
    out.write_bytes(blob)
    print(f"[{name}] imports={len(imports)} exports={len(targets)} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def link_and_pack_exe(name, mod, objs, imports):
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

    script = HERE / "link_exe_baksrvs.ld"
    all_objs = objs + [thunk_obj]

    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (max(text_end(pass1), 0) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots / {len(blocks)} provider(s))")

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
    # Baksrvs.mmp EPOCSTACKSIZE 0x5000 (heap keeps the genuine exe defaults).
    struct.pack_into("<3i", blob, 56, 4096, 1048576,
                     mod.get("stack", 8192))
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.EXE"
    out.write_bytes(blob)
    print(f"[{name}] imports={len(imports)} exports=0 (EXE) "
          f"stack={mod.get('stack', 8192):#x} iat={iat_start:#x} "
          f"-> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.
                                 RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default: "
                         "baksrv then baksrvs, in that order -- baksrvs "
                         "imports from BAKSRV.DLL)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports only")
    args = ap.parse_args()

    # baksrv must be built (and resident) before baksrvs can bind to it.
    modules = args.module or ["baksrv", "baksrvs"]
    if args.module and "baksrvs" in modules and "baksrv" not in modules:
        if not (OUT / "BAKSRV.DLL").exists():
            raise SystemExit("baksrvs needs BAKSRV.DLL resident in "
                             f"{OUT}: build baksrv first")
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
