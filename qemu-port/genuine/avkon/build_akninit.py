#!/usr/bin/env python3
"""build_akninit.py -- build the GENUINE AKNINIT.DLL (AvKon ECOM init plugin).

Source is the unmodified upstream file named by the real MMP in
upstream-symbian/oss.FCL.sf.mw.classicui/uifw/AvKon (read-only, never written):

  initsrc/akninit.mmp
      TARGET      akninit.dll, TARGETTYPE plugin,
      UID         0x10009D8D 0x100056C8,
      SOURCEPATH  ../initsrc, SOURCE akninit.cpp,
      LIBRARY     euser cone eikcore avkon eikctl eikcoctl eikdlg eikcdlg ws32
  -> AKNINIT.DLL, the ECOM plugin REComSession::ListImplementationsL(
     KUidUikonLibraryValue=0x10004CC1) returns for CEikonEnv::LoadLibrariesL
     (EIKENV.CPP:1411); ordinal 1 is ImplementationGroupProxy(TInt&), whose
     table maps KAknInitImplUid (0x10232239) to NewLibraryL -> the
     CAknDllInitializer that installs the AvKon/EikStd control, dialog,
     cdlg and coctl factories into CEikonEnv.

Export policy: the shipped EABI/AKNINITU.DEF is stale relative to the source
(its sole entry, CAknDllInitializer::NewL @1, no longer exists in
initsrc/akninit.cpp; the modern source exports the ECOM
ImplementationGroupProxy).  Every TARGETTYPE plugin in this tree binds ordinal
1 to _Z24ImplementationGroupProxyRi from compiled source (same policy as
genuine/caappscanner/build_caappscanner.py); the export is verified present in
the linked ELF, never stubbed.

Imports: every call site resolves to a PE2 import slot bound from the genuine
EABI .def ordinal of a provider image resident in genuine/build/ (euser is the
prebuilt resident kernel image).  Fail-closed: an unresolved symbol stops the
build; this module declares NO allowed stubs.

Include roots are the proven avkon chunk's generated casefold tree
(genuine/avkon/inc, including the rcomp-generated avkon.rsg the source's
R_AVKON_STATUS_PANE comes from) plus a small casefold tree generated into this
chunk's obj/ for the two MMP USERINCLUDE dirs the avkon chunk does not carry
(initsrc's ../initinc and EikStd/cdlginc: akninit.h, AKNINIT.HRH, EIKCDFTY.H,
EIKCDLIB.H).

Usage (from qemu-port/):
  python3 genuine/avkon/build_akninit.py                  # build AKNINIT.DLL
  python3 genuine/avkon/build_akninit.py --compile-only   # report imports
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/avkon
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

AVKON = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui" / "uifw" / "AvKon"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
UIKON = UP / "commonuisupport" / "uikon"
CONE = UP / "lafagnosticuifoundation" / "cone"
EIKSTD = UP / "uifw" / "EikStd"
EIKCTL = UP / "uifw" / "eikctl"
WSERV = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics" / \
    "windowing" / "windowserver"
UPOS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
OSSRV = UPOS
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb                     # noqa: E402
import pack_multi                              # noqa: E402
from elf2e32 import K_MAX_IMPORT_DLLS           # noqa: E402
from mke32 import (crc32_symbian, uid_checksum, KImageCrcInitialiser,  # noqa: E402
                   KDynamicLibraryUidValue, KImageDll)

NAME = "akninit"
UID2 = 0x10009D8D          # TARGETTYPE plugin (KUidEcomPlugin)
UID3 = 0x100056C8          # plugin dll_uid, matches 100056C8.rss
IAT_ALIGN = 16
CODE_BASE = gb.CODE_BASE
OBJ = HERE / "obj"
INC_GEN = HERE / "inc"                     # avkon chunk's casefold tree (ro)
MINI_INC = OBJ / "akninit_inc"             # this chunk's own casefold additions
OUT = PORT / "genuine" / "build"

SOURCE = AVKON / "initsrc" / "akninit.cpp"

# The two MMP USERINCLUDE roots the avkon chunk's tree does not carry
# (initsrc's ../initinc and ../../EikStd/cdlginc).
MINI_DIRS = [AVKON / "initinc", EIKSTD / "cdlginc"]

# ordinal 1: the ECOM ImplementationGroupProxy(TInt&) from akninit.cpp's
# EXPORT_C definition (see module docstring: the shipped AKNINITU.DEF is stale).
EXPORTS = [(1, "_Z24ImplementationGroupProxyRi")]
ALLOWED_STUBS = []        # closed: no stub is permitted for this module

# Provider defs, MMP LIBRARY order first (euser cone eikcore avkon eikctl
# eikcoctl eikdlg eikcdlg ws32), then the resident framework images the
# E32 runtime needs for array/ecom support.  A provider binds only when its
# genuine image is resident in genuine/build/ (euser is the prebuilt resident
# kernel image and always binds).
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("cone", CONE / "eabi" / "CONEU.DEF"),
    ("eikcore", UIKON / "eabi" / "EIKCOREU.DEF"),
    ("avkon", AVKON / "EABI" / "AVKONU.def"),
    ("eikctl", EIKCTL / "EABI" / "EIKCTLU.DEF"),
    ("eikcoctl", EIKSTD / "EABI" / "EIKCOCTLU.DEF"),
    ("eikdlg", EIKSTD / "EABI" / "EIKDLGU.DEF"),
    ("eikcdlg", EIKSTD / "EABI" / "EIKCDLGU.DEF"),
    ("ws32", WSERV / "eabi" / "WS322U.DEF"),
    ("bafl", UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" /
     "eabi" / "EComu.def"),
]
ALWAYS_RESIDENT = {"euser"}

ENTRY_STUB = """\
/* Generated by build_akninit.py: DLL entry stub.  An E32 polymorphic (ECOM)
   plugin DLL has no process entry point; the E32 header's entry offset must
   still point at valid code, so it points here. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_HEADER = """\
/* Generated by build_akninit.py: PE2 import thunks (one per import slot).
   Each thunk is called normally (R_386_PC32) and jumps through its IAT slot,
   which the kernel loader overwrites with the provider's real export. */
.section .text
"""


def run(*args):
    # The harness exports LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++, which breaks the host cc1plus/as; strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True,
                       text=True, env=env)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def build_mini_tree():
    """Casefold tree for the include roots the avkon chunk does not carry."""
    MINI_INC.mkdir(parents=True, exist_ok=True)
    for srcdir in MINI_DIRS:
        if not srcdir.is_dir():
            raise SystemExit(f"[{NAME}] missing include root: {srcdir}")
        for f in srcdir.iterdir():
            if not f.is_file():
                continue
            for alias in (f.name, f.name.lower(), f.name.upper(),
                          f.stem + f.suffix.lower(),
                          f.stem.lower() + f.suffix,
                          f.stem.upper() + f.suffix.upper(),
                          f.stem[0].lower() + f.stem[1:] + f.suffix,
                          f.stem[0].upper() + f.stem[1:] + f.suffix):
                link = MINI_INC / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())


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


def provider_tables():
    """[(provider, {symbol: ordinal})] for the bindable providers, def order."""
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        if key not in ALWAYS_RESIDENT and \
                not (OUT / f"{key.upper()}.DLL").exists():
            print(f"warning: provider {key} not resident in {OUT} "
                  f"(no {key.upper()}.DLL); its imports cannot bind")
            continue
        tables.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return tables


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


PORT_SHIMS = """\
// Generated by build_akninit.py: port glue for the genuine AKNINIT build.
// PORT GLUE, not Symbian source, and generated into this chunk's obj/ only.
//
// The genuine EUSER.DLL in this workspace exports no global operator delete
// (bx86gcc/euseru.def has no _ZdlPv entry), so the `delete iCDlgDialogFactory'
// / `delete iAppUiFactory' expressions akninit.cpp emits have no provider.
// Allocation needs no shim: e32base.h's global operator new(ELeave) is inline
// and compiles to the real EUSER import User::AllocZL (ordinal 654).  The
// deletes therefore pair with it exactly -- User::Free (EUSER ordinal 644),
// the genuine counterpart of that allocator.  Nothing is reimplemented and
// nothing is leaked.  (Same glue as genuine/aknpictographimpl's port_shims.)
#include <e32base.h>

void operator delete(void* aPtr)                    { User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int)      { User::Free(aPtr); }
void operator delete[](void* aPtr)                  { User::Free(aPtr); }
void operator delete[](void* aPtr, unsigned int)    { User::Free(aPtr); }
"""


def compile_source(src, obj, incs, defines, flags):
    cmd = [gb.compiler_for(src)] + flags
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")
    return obj


def build(compile_only=False):
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    build_mini_tree()
    if not SOURCE.exists():
        raise SystemExit(f"[{NAME}] missing source: {SOURCE}")
    if not INC_GEN.is_dir():
        raise SystemExit(f"[{NAME}] avkon chunk include tree missing: "
                         f"{INC_GEN} (build genuine/avkon/build_avkon.py "
                         f"first)")
    incs = [MINI_INC, INC_GEN] + list(gb.GENUINE_INCLUDES) + \
        [HERE / "imports" / "inc"]
    # EKA2 drops the #ifndef EKA2 E32Dll(TDllReason) block the E32 plugin ABI
    # does not use (same define set the genuine aknlayout2scalable chunk adds);
    # -Wno-narrowing/-fpermissive are the same concessions the avkon chunk's
    # driver makes for the genuine headers' TUid-style brace initialisers.
    defines = list(gb.GENUINE_DEFINES) + ["__X86GCC__", "EKA2"]
    flags = list(gb.COMPILE_FLAGS) + ["-Wno-narrowing", "-fpermissive"]

    objs = [OBJ / f"{NAME}_{SOURCE.stem}_0.o"]
    print(f"[{NAME}] compile {SOURCE.name} (unmodified upstream)", flush=True)
    compile_source(SOURCE, objs[0], incs, defines, flags)

    # generated port glue (operator delete -> User::Free), a chunk-local
    # intermediate in obj/, exactly the aknpictographimpl port_shims recipe
    shims = OBJ / f"{NAME}_port_shims.cpp"
    shims.write_text(PORT_SHIMS)
    objs.append(compile_source(shims, OBJ / f"{NAME}_port_shims.o",
                               incs, defines, flags))

    undef = nm_set("-u", *[str(o) for o in objs]) - \
        nm_set("--defined-only", *[str(o) for o in objs]) - {"__divdi3"}
    providers = provider_tables()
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
        raise SystemExit(f"[{NAME}] more than K_MAX_IMPORT_DLLS="
                         f"{K_MAX_IMPORT_DLLS} provider blocks")
    print(f"[{NAME}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    for sym, key, ordinal in imports:
        print(f"    import {key} @{ordinal} {sym}")
    for s in stubs:
        print(f"    UNRESOLVED {s}")
    (OBJ / f"{NAME}_unknown.json").write_text(json.dumps(
        {"module": NAME, "stubs": sorted(stubs),
         "imports": [[s, k, o] for s, k, o in imports]}, indent=1) + "\n")
    unknown = sorted(set(stubs) - set(ALLOWED_STUBS))
    if unknown:
        raise SystemExit(f"[{NAME}] {len(unknown)} unresolved symbol(s) no "
                         f"genuine provider def covers (fail closed, no "
                         f"stub permitted): {unknown[:8]}")
    if compile_only:
        return None
    return link_and_pack(objs, imports)


def link_and_pack(objs, imports):
    exports = EXPORTS
    symbols_defined = nm_set("--defined-only", *[str(o) for o in objs])
    missing = [(o, e) for o, e in exports if e not in symbols_defined]
    if missing:
        raise SystemExit(f"[{NAME}] exports with no compiled source "
                         f"(refusing to emit a stub export): {missing}")

    pad = OBJ / f"{NAME}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{NAME}_export_pad.o"
    if run("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)).returncode:
        raise SystemExit(f"[{NAME}] export pad asm failed")

    entry_obj = write_asm(OBJ / f"{NAME}_entry.S", ENTRY_STUB)

    thunks = OBJ / f"{NAME}_thunks.S"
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

    # The avkon chunk's own link script: same bases/sections as the shared
    # link_dll.ld, plus it DISCARDS .init_array/.fini_array (which pack_multi
    # rejects as an extra allocated section).  The only .init_array entry this
    # image has is the ctor of akninit.cpp's function-local _LIT(KPanicCat),
    # which writes zeros into zero-initialised .bss -- discarding it is
    # behaviour-preserving, the same choice the avkon/uikon images make.
    script = HERE / "link_dll_avkon.ld"
    all_objs = [entry_obj] + objs + [thunk_obj] + [pad_obj]

    # -- pass 1: measure .text (IAT slot symbols are ABS, not yet defined) ----
    pass1 = OBJ / f"{NAME}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{NAME}] pass1 link failed")
    iat_start = (max(text_end(pass1), 0) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{NAME}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots from {len(blocks)} provider(s))")

    # -- final link -----------------------------------------------------------
    elf = OBJ / f"{NAME}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{NAME}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        if exp not in symbols:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp!r} -> ELF "
                             f"symbol missing from final link")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp} outside code")
        targets.append(target)

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=UID3))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, UID2, UID3,
                     uid_checksum(KDynamicLibraryUidValue, UID2, UID3))
    flags_v, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags_v | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{NAME}] export pad overlaps the IAT")
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96,
                    max(text_size, export_dir_off + 4 * len(targets)))
    # akninit.mmp sets no epocstacksize/epocheapsize: keep the E32 defaults
    # pack_multi stamps.
    print(f"[{NAME}] UID3={UID3:#010x} imports={len(imports)} "
          f"exports={len(targets)} iat={iat_start:#x}")
    for sym, provider, ordinal in imports:
        print(f"  import {provider} @{ordinal} {sym}")
    for ordinal, exp in exports:
        print(f"  export ord {ordinal} {exp}")
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / "AKNINIT.DLL"
    out.write_bytes(blob)
    print(f"[{NAME}] -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.
                                 RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile the source and report imports only")
    args = ap.parse_args()
    out = build(compile_only=args.compile_only)
    if out:
        if run(sys.executable, TOOLS / "e32read.py", out,
               "--quiet").returncode:
            raise SystemExit(f"[{NAME}] e32read rejected {out}")
        print(f"[{NAME}] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
