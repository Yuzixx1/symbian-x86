#!/usr/bin/env python3
"""build_aknpictographimpl.py -- build the GENUINE AKNPICTOGRAPHIMPL.DLL as PE2 E32.

Source is the unmodified upstream tree named by the real MMP in
upstream-symbian/oss.FCL.sf.mw.uiresources/pictographs/AknPictograph
(read-only, never written):

  group/AknPictographImpl.mmp
      TARGET      AknPictographImpl.dll, TARGETTYPE DLL,
      UID         0x101F8611 0x00000000,
      SOURCEPATH  ../src, USERINCLUDE ../inc ../generated,
      SOURCE      AknPictographFactory.cpp AknPictographDrawer.cpp
                  AknPictographAnimator.cpp AknPictographPanic.cpp
                  AknStaticPictographDefKey.cpp AknAnimatedPictographDefKey.cpp
                  AknPictographExport.cpp,
      LIBRARY     FBSCLI CONE ACTIVITYMANAGER EUSER GDI BITGDI,
      DEFFILE     EABI/AknPictographImplU.DEF
      -> AKNPICTOGRAPHIMPL.DLL  the polymorphic pictograph *implementation*
                                 DLL that AKNPICTOGRAPH.DLL loads from
                                 z:\\sys\\bin and calls at ordinal 1:
                                 PictographDrawerFactoryFunctionL(
                                 MAknPictographAnimatorCallBack&)
                                 (_Z32PictographDrawerFactoryFunctionLR30
                                  MAknPictographAnimatorCallBack).

All seven SOURCEs are compiled here, unmodified.  Nothing is reimplemented and
no pictograph data is invented: the drawer's glyph metrics come from the
generated upstream headers (generated/AknPictographDefinitions.h,
generated/AknPictographRange.h) and the glyph *art* is only ever read at run
time from the genuine resource MBMs the MMP's own build produces
(AknPictographFactory::LoadBitmapsL -> z:\\resource\\aknpictograph<height>.mbm
and ...mask<height>.mbm).  If those MBMs are absent the genuine
User::LeaveIfError fails the load, which is the fail-closed answer: the DLL
draws nothing rather than drawing invented art.

Conventions are the proven genuine-source pipeline (tools/genuine_build.py
compile flags/defines and .def parser, a generated casefold include tree,
positional genuine EABI export table, PE2 packing with one import block per
provider via genuine/pack_multi.py, tools/e32read.py validation), the same
recipe genuine/aknpictograph/build_aknpictograph.py uses for the companion
interface DLL.

Imports: every call site resolves to a PE2 import slot bound from the genuine
eabi .def ordinal of a provider DLL that is resident in genuine/build/ --
EUSER (kernelhwsrv/kernel/eka/bx86gcc/euseru.def, the prebuilt resident
image), GDI (GDI2U.def), FBSCLI (FBSCLI2U.DEF), BITGDI (BITGDI2U.DEF) and
CONE (CONEU.DEF).  The MMP's sixth library, ACTIVITYMANAGER, has NO source
anywhere in this workspace (upstream
oss.FCL.sf.os.ossrv/genericservices/s60compatibilityheaders/activitymanager/
activitymanager.h is an empty "#include <bafl/activitymanager.h>" shim, and
BAFL's eabi def exports no CUserActivityManager symbol), so the three
CUserActivityManager call sites fall back to zero-returning port stubs
generated into imports/aknpictographimpl_stubs.S and recorded in
obj/aknpictographimpl_stubs.json.  That list is CLOSED: allowed_stubs below
names exactly those symbols and any other undefined symbol stops the build,
so an unbound call can never silently become a zero.

Port glue is confined to genuine/aknpictographimpl/ and consists of:

  * imports/inc/activitymanager.h -- declarations only, for the absent S60
    header, so the genuine AknPictographAnimator.cpp compiles; no inline
    bodies, no behaviour.  (The casefold tree also serves the
    <bafl/activitymanager.h> spelling the S60 shim forwards to.)
  * imports/inc/aknpictographimpl_prefix.h -- force-included, supplying the two
    declarations CONE's headers assume from earlier SDK headers in a device
    build (CParaFormat, CBaActiveScheduler), from the port's declarations-only
    substitutes in genuine/uikon/imports/inc; no inline bodies, no behaviour.
  * imports/port_shims.cpp -- operator delete pairing the genuine
    User::Alloc/AllocL/AllocZL side with User::Free, because the genuine
    EUSER.DLL exports no operator delete.  Allocation needs no shim:
    <e32base.h> declares the global operator new family inline.

An export that had no compiled source stops the build, failed closed, rather
than being filled with a stub.

Usage (from qemu-port/):
  python3 genuine/aknpictographimpl/build_aknpictographimpl.py
  python3 genuine/aknpictographimpl/build_aknpictographimpl.py --compile-only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent        # qemu-port/genuine/aknpictographimpl
PORT = HERE.parent.parent                     # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

UP = REPO / "upstream-symbian"
UIRES = UP / "oss.FCL.sf.mw.uiresources"
PICTO = UIRES / "pictographs" / "AknPictograph"
PICTO_API = UIRES / "uiresources_pub" / "pictograph_api" / "inc"
CLASSICUI = UP / "oss.FCL.sf.mw.classicui"
CONE = CLASSICUI / "lafagnosticuifoundation" / "cone"
UIKON = CLASSICUI / "commonuisupport" / "uikon"
UILAF = CLASSICUI / "commonuisupport" / "uilaf"
GUL = CLASSICUI / "lafagnosticuifoundation" / "uigraphicsutils"
UPOS = UP / "oss.FCL.sf.os.ossrv"
GRAPH = UP / "oss.FCL.sf.os.graphics"
GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
BITGDI = GRAPH / "graphicsdeviceinterface" / "bitgdi"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
SCREENDRIVER = GRAPH / "graphicsdeviceinterface" / "screendriver"
WSERV = GRAPH / "windowing" / "windowserver"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (variant/qemu_variant.h)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- casefold include tree ---------------------------------------------------
# Linux g++ include lookup is case-sensitive while the genuine sources spell
# Epoc32 headers in their original mixed case (<gdi.h> for GDI.H, <coecntrl.h>
# for COECNTRL.H, ...), so the tree carries every spelling by aliasing the real
# headers, plus the <graphics/...>/<uikon/...> subdirectories those includes
# use.  The roots are the ones genuine/uikon/build_uikon.py proves for the
# CONE/UIKON layer this image links against, plus the pictograph component's own
# inc/ and generated/.
CASEFOLD_DIRS = {
    "": [PICTO / "inc", PICTO / "generated", PICTO_API,
         CONE / "inc", UIKON / "coreinc", UILAF / "inc",
         GUL / "gulinc", WSERV / "inc", WSERV / "inc" / "Graphics",
         GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
         EKA / "include",
         KH / "userlibandfileserver" / "fileserver" / "inc",
         PORT / "genuine" / "gdi" / "imports" / "inc",
         PORT / "genuine" / "uikon" / "imports" / "inc",
         IMPORTS / "inc"],
    "graphics": [GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc", WSERV / "inc",
                 WSERV / "inc" / "Graphics",
                 PORT / "genuine" / "gdi" / "imports" / "inc",
                 IMPORTS / "inc"],
    "graphics/gdi": [GDI / "inc"],
    "Graphics/gdi": [GDI / "inc"],
    "graphics/bitgdi": [BITGDI / "inc"],
    "bitgdi": [BITGDI / "inc"],
    "graphics/fbs": [FBS / "inc"],
    "graphics/cone": [CONE / "inc"],
    "uikon": [UIKON / "coreinc"],
    "uiklaf/private": [UILAF / "inc"],
    "uiklaf/public": [UILAF / "inc"],
    "graphics/uigraphicsutils": [GUL / "gulinc"],
    # the absent ACTIVITYMANAGER header: <activitymanager.h> and the
    # <bafl/activitymanager.h> the S60 shim forwards to, both declarations only
    "bafl": [IMPORTS / "inc"],
}

INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<\">]+)[>\"]')

# --- module, one per MMP -----------------------------------------------------
MODULES = {
    # pictographs/AknPictograph/group/AknPictographImpl.mmp
    "aknpictographimpl": {
        "kind": "dll",
        # MMP: "UID 0x101F8611 0x00000000" -> UID2/UID3 for a TARGETTYPE DLL
        "uid2": 0x101F8611, "uid3": 0x00000000,
        "def": PICTO / "EABI" / "AknPictographImplU.DEF",
        "sources": [PICTO / "src" / "AknPictographFactory.cpp",
                    PICTO / "src" / "AknPictographDrawer.cpp",
                    PICTO / "src" / "AknPictographAnimator.cpp",
                    PICTO / "src" / "AknPictographPanic.cpp",
                    PICTO / "src" / "AknStaticPictographDefKey.cpp",
                    PICTO / "src" / "AknAnimatedPictographDefKey.cpp",
                    PICTO / "src" / "AknPictographExport.cpp"],
        "glue": [IMPORTS / "port_shims.cpp"],
        # -include: the declarations CONE's headers assume from earlier SDK
        # headers in a device build (CParaFormat, CBaActiveScheduler); see the
        # prefix file's header comment.
        "prefix": "aknpictographimpl_prefix.h",
        "incs": [PICTO / "src", PICTO / "inc", PICTO / "generated",
                 PICTO_API, CONE / "inc", UIKON / "coreinc", UILAF / "inc",
                 GUL / "gulinc", WSERV / "inc"],
        # CLOSED stub list: the MMP's ACTIVITYMANAGER.LIB, which has no source
        # and no resident image in this workspace (see the module docstring).
        # Any other unresolved symbol is a build failure, never a stub.
        "allowed_stubs": [
            "_ZN20CUserActivityManager4NewLEN7CActive9TPriorityE",
            "_ZN20CUserActivityManager5StartEi9TCallBackS0_",
            "_ZN20CUserActivityManagerD1Ev",
            "_ZN20CUserActivityManagerD2Ev",
        ],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  A provider's import block is bound from
# its genuine EABI .def ordinal order; an import resolves to a provider only
# when the provider's genuine image is resident in genuine/build/ (EUSER is the
# prebuilt resident image and is always bound).  Order matches the LIBRARY list
# of AknPictographImpl.mmp first (FBSCLI CONE EUSER GDI BITGDI), then the
# resident genuine images the UIKON layer needs.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("cone", CONE / "eabi" / "CONEU.DEF"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("bafl", UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
]
ALWAYS_RESIDENT = {"euser"}

DLL_ENTRY_STUB = """\
/* Generated by build_aknpictographimpl.py: DLL entry stub.  An E32 polymorphic
   DLL has no process entry point (AKNPICTOGRAPH.DLL reaches it through
   RLibrary::Load + Lookup(1)); the E32 header's entry offset must still point
   at valid code, so it points here. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_HEADER = """\
/* Generated by build_aknpictographimpl.py: PE2 import thunks (one per import
   slot).  Each thunk is called normally (R_386_PC32) and jumps through its
   IAT slot (R_386_32 against an SHN_ABS symbol), which the kernel loader
   overwrites with the provider's real export address. */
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
    r = run(*cmd)
    if r.returncode:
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
    genuine/build/.  Anything else must be covered by the module's CLOSED
    allowed_stubs list or the build fails."""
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
        if key == name:
            continue
        tables.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return tables


def stub_body(module, symbols):
    body = [f"/* Generated by build_aknpictographimpl.py: zero-returning port "
            f"stubs for {module}.  These are genuine *imports* of the upstream "
            f"source whose provider image does not exist in this workspace "
            f"yet (ACTIVITYMANAGER.LIB -- see README.md), never exports and "
            f"never pictograph data.  Manifest: "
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
    if mod.get("prefix"):
        flags += ["-include", str(IMPORTS / "inc" / mod["prefix"])]
    for src in mod["sources"] + mod.get("glue", []):
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")
    objs = []
    for i, src in enumerate(mod["sources"] + mod.get("glue", [])):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        objs.append(compile_one(src, obj, incs, defines, flags))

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
    # FAIL CLOSED: an unresolved symbol outside the module's declared stub list
    # is a blocker, not something to zero-fill.
    unknown = sorted(set(stubs) - set(mod["allowed_stubs"]))
    if unknown:
        for s in unknown:
            print(f"    UNDECLARED STUB {s}")
        raise SystemExit(f"[{name}] {len(unknown)} unresolved symbol(s) that no "
                         f"genuine provider def and no declared stub covers "
                         f"(see above): refusing to zero-fill")
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    for s in stubs:
        print(f"    stub {s}")
    (OBJ / f"{name}_unknown.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")
    if compile_only:
        return None
    return link_and_pack(name, mod, objs, imports, stubs)


def link_and_pack(name, mod, objs, imports, stubs):
    # -- exports --------------------------------------------------------------
    # Every .def entry must come from compiled genuine source.  No trap policy:
    # a slot this toolchain cannot emit stops the build instead of being filled
    # with a stub that would look genuine.
    exports = gb.parse_def(mod["def"])
    defined = nm_set("--defined-only", *[str(o) for o in objs])
    missing = [(ordinal, exp) for ordinal, exp in exports
               if exp not in defined]
    if missing:
        raise SystemExit(f"[{name}] .def exports with no source (refusing to "
                         f"emit a stub export): {missing}")
    extra_objs = []

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    if run("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)).returncode:
        raise SystemExit(f"[{name}] export pad asm failed")
    extra_objs.append(pad_obj)

    if stubs:
        stubs_file = IMPORTS / f"{name}_stubs.S"
        stubs_file.write_text(stub_body(name, sorted(stubs)))
        extra_objs.append(write_asm(stubs_file, stubs_file.read_text()))
    elif (IMPORTS / f"{name}_stubs.S").exists():
        (IMPORTS / f"{name}_stubs.S").unlink()   # stale from an earlier build
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")

    entry_obj = write_asm(OBJ / f"{name}_entry.S", DLL_ENTRY_STUB)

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

    script = HERE / "link_dll_aknpictographimpl.ld"
    all_objs = [entry_obj] + objs + [thunk_obj] + extra_objs

    # -- pass 1: measure .text (IAT slot symbols are ABS, not yet defined) ----
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (max(text_end(pass1), 0) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots from {len(blocks)} provider(s))")

    # -- final link -----------------------------------------------------------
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
                             f"symbol missing from final link")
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
    # No epocstacksize/epocheapsize in AknPictographImpl.mmp: keep the E32
    # defaults (4096 / 1048576 / 8192), exactly as pack_multi stamps them.
    print(f"[{name}] imports={len(imports)} exports={len(targets)} "
          f"iat={iat_start:#x}")
    for sym, provider, ordinal in imports:
        print(f"  import {symbols[sym][0] - CODE_BASE:#06x} {provider} "
              f"@{ordinal} {sym}")
    for ordinal, exp in exports:
        print(f"  export ord {ordinal} {exp}")
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.DLL"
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

    modules = args.module or ["aknpictographimpl"]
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
