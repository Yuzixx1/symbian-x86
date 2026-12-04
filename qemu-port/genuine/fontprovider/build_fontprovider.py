#!/usr/bin/env python3
"""build_fontprovider.py -- build the GENUINE FONTUTILS.DLL and
FONTPROVIDER.DLL (S60 font provisioning) as PE2 E32 images.

Sources are the unmodified files named by the real MMPs in
upstream-symbian/oss.FCL.sf.mw.uiresources/fontsupport (read-only, never
written):

  fontutils/FontUtils/group/FontUtils.mmp
      target fontutils.dll, UID 0x10005522 0x1020509D, sourcepath ../src
      4 sources: AknFontUtilsDll.cpp AknFontId.cpp AknFontSpecification.cpp
                  AknFontProviderSuppliedMetrics.cpp
      exports EABI/FONTUTILSU.DEF (27 positional ordinals, no ABSENT slots)
      -> TAknFontId::IsEncodedFont/FontIdForStartupNormalFont, the whole
         TAknFontSpecification API and TAknFontProviderSuppliedMetrics.

  fontprovider/Group/FontProvider.mmp
      target fontprovider.dll, UID 0x10005522 0x1020509C, sourcepath ../Src
      1 source: FontProvider.cpp
      exports EABI/FONTPROVIDERU.DEF (8 positional ordinals)
      -> AknFontProvider::CreateFontFromMetrics / CreateFontFromTypefaceAnd
         Metrics / HasBaselineCorrection / BaselineDeltaForCharacter /
         FontProviderIndexFromFontSpec / MinimumBaselineDeltaForDescriptor /
         InitializeSystemL / GetFontSpecFromMetrics.

Why this image pair exists (PHASE-14): AVKON's
CAknFontIdLayoutFont::SupplyFont() returns
AknFontProvider::CreateFontFromMetrics(...), which had been a ZERO-RETURNING
LOCAL STUB (obj/avkon_stubs.json) because no genuine image provided it, so
CAknLayoutFont::Update() got err==KErrNone with font==NULL and faulted reading
iNonDynamicFont->Handle() (+0xc, CFbsFont::iFbs) through the NULL object
(measured #PF cr2=0x0000000c eip=0x0124fefe pid=27/31, EIKENV construction).
Binding these genuine providers removes the stub; it does not patch the call
site.  Wiring FONTUTILS/FONTPROVIDER in as providers for AVKON/EIKCORE/
EIKCOCTL belongs to those images' builders -- nothing outside
genuine/fontprovider/ is touched by this script.

Conventions are the proven genuine-source pipeline (tools/genuine_build.py
compile flags/defines and .def parser, a generated casefold include tree,
positional genuine EABI export table, PE2 packing with one import block per
provider via genuine/pack_multi.py, tools/e32read.py validation), taken from
genuine/featmgr/build_featmgr.py (multi-module DLL shape).

Provider DLLs (real PE2 import blocks, genuine .def ordinal order; a
provider binds only when its genuine image is resident in genuine/build/):
  euser              kernelhwsrv/kernel/eka/bx86gcc/euseru.def
  gdi                graphics_device_interface gdi eabi/GDI2U.def
  fbscli             fbs eabi/FBSCLI2U.DEF
  cone               classicui cone eabi/CONEU.DEF
  eikcore            uikon eabi/EIKCOREU.DEF
  bafl               ossrv apputils eabi/BAFLu.DEF
  efsrv              fileserver eabi/efsrvu.def
  centralrepository  persistentdata centralrepository eabi/CENTRALREPOSITORYU.DEF
  featmgr            persistentdata featuremgr eabi/featmgru.def
  fntstr             textandloc fontstore eabi/fntstr2U.def
  fontutils          (this builder's sibling image, FONTUTILSU.DEF)

Libraries the MMPs name that no genuine image in this tree provides (egul,
fntstr symbol bodies actually referenced, fontutils for the provider's own
def) are resolved to zero-returning link stubs recorded in
obj/<module>_stubs.json, exactly the genuine/ecom/imports/ precedent.

Usage (from qemu-port/):
  python3 genuine/fontprovider/build_fontprovider.py
  python3 genuine/fontprovider/build_fontprovider.py --module fontutils
  python3 genuine/fontprovider/build_fontprovider.py --compile-only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent        # qemu-port/genuine/fontprovider
PORT = HERE.parent.parent                     # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
FONTUTILS = UIRES / "fontsupport" / "fontutils" / "FontUtils"
FONTPROVIDER = UIRES / "fontsupport" / "fontprovider"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
CONE = UP / "lafagnosticuifoundation" / "cone"
UIKON = UP / "commonuisupport" / "uikon"
GUL = UP / "lafagnosticuifoundation" / "uigraphicsutils"
GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
WSERV = GRAPH / "windowing" / "windowserver"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                    # noqa: E402  (PE2 packer, N providers)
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
# The genuine sources spell includes case-insensitively (<e32std.h>,
# <AknFontProvider.h>) exactly as the other genuine builds handle; the
# epoc32/include layout is reconstructed as a symlink tree (generated, never
# committed).
CASEFOLD_DIRS = {
    "": [
        FONTUTILS / "inc",                       # AknFontUtilsPanic.h
        UIRES / "uiresources_plat" / "extended_fonts_api" / "inc",
        UIRES / "uiresources_pub" / "font_definition_api" / "inc",
        UIRES / "uiresources_plat" / "cdl_api" / "inc",
        UIRES / "layouts" / "cdl" / "inc",     # CdlDef.h (CdlEngDef.h)
        UIRES / "uiresources_plat" / "layout_data_api" / "inc",
        UIRES / "layouts" / "aknlayout2" / "generated_inc",  # cdlfont.cdl.common.h
        UIRES / "uiresources_plat" / "layout_system_private_api" / "inc",
        UIRES / "uiresources_plat" / "language_code_definitions_api" / "inc",
        CONE / "inc",                           # COEMAIN.H
        UIKON / "coreinc",                      # EIKENV.H, EIKAPPUI.H
        UP / "commonuisupport" / "uilaf" / "inc",   # uikon.hrh
        GUL / "gulinc",                         # GULUTIL.H
        GDI / "inc",                            # GDI.H
        WSERV / "inc",                          # w32std.h (coemain.h)
        GRAPH / "graphicsdeviceinterface" / "screendriver" / "inc",
        PDATA / "featuremgmt" / "featuremgr" / "inc",   # featmgr.h
        REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
        "lowlevellibsandfws" / "apputils" / "inc",     # babitflags.h
        TXTLOC / "textrendering" / "texthandling" / "inc",  # txtfrmat.h
        TXTLOC / "textrendering" / "textformatting" / "inc",  # frmtlay.h
        UP / "classicui_plat" / "ui_framework_definitions_api" / "inc",  # avkon.hrh
        UIRES / "uiresources_pub" / "layout_id_definitions_api" / "inc",  # AknLayout2Id.h
        REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
        "genericservices" / "mimerecognitionfw" / "inc",  # apmstd.h
        REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport" /
        "appfw" / "apparchitecture" / "inc",   # apaflrec.h (eikenv.h)
        REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport" /
        "appfw" / "viewserver" / "inc",         # vwsdef.h (coeview.h)
        PORT / "genuine" / "fonts" / "fntstr" / "inc",  # openfont.h
        IMPORTS / "inc",
    ],
    # openfont.h pulls <ecom/ecom.h>
    "ecom": [REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
             "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc",
             IMPORTS / "inc"],
    # <uikon/eikdefmacros.h> (SYMBIAN_ENABLE_SPLIT_HEADERS block)
    "uikon": [UIKON / "coreinc"],
    # gdi.h pulls <graphics/gdi/glyphsample.h>; openfont.h pulls
    # <graphics/openfontconstants.h>; bitmap.h pulls <graphics/bitmapuid.h>
    # (same dir set genuine/fonts/fntstr compiles these headers against)
    "graphics/gdi": [GDI / "inc"],
    "graphics": [GDI / "inc", FBS / "inc", WSERV / "inc",
                WSERV / "inc" / "Graphics",
                GRAPH / "graphicsutils" / "commongraphicsheaders" / "inc",
                TXTLOC / "fontservices" / "fontstore" / "inc",
                IMPORTS / "inc"],
    # uikon.hrh pulls <uiklaf/private/pluginuid.hrh>
    "uiklaf/private": [UP / "commonuisupport" / "uilaf" / "inc"],
    # coemain.h pulls <graphics/cone/coescheduler.h>
    "graphics/cone": [CONE / "inc"],
    # bitstd.h pulls <bitgdi/bitgcextradata.h>
    "bitgdi": [GRAPH / "graphicsdeviceinterface" / "bitgdi" / "inc"],
    # gulbordr.h pulls <graphics/uigraphicsutils/gullogicalborder.h>
    "graphics/uigraphicsutils": [GUL / "gulinc"],
}

INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<">]+)[">]')

# --- module, one per MMP -----------------------------------------------------
MODULES = {
    # fontutils/FontUtils/group/FontUtils.mmp
    "fontutils": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x1020509D,
        "def": FONTUTILS / "EABI" / "FONTUTILSU.DEF",
        "sources": [FONTUTILS / "src" / n for n in (
            "AknFontUtilsDll.cpp", "AknFontId.cpp",
            "AknFontSpecification.cpp", "AknFontProviderSuppliedMetrics.cpp",
        )],
    },
    # fontprovider/Group/FontProvider.mmp
    "fontprovider": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x1020509C,
        "def": FONTPROVIDER / "EABI" / "FONTPROVIDERU.DEF",
        "sources": [FONTPROVIDER / "Src" / "FontProvider.cpp"],
        # This chunk's only port glue: the C++ operator new/delete pair that
        # forwards to the genuine EUSER heap (EUSER exports no operators),
        # the same recipe genuine/wserv and genuine/featmgr compile.
        "glue": [IMPORTS / "port_shims.cpp"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  A provider's import block is bound from
# its genuine EABI .def ordinal order; an import resolves to a provider only
# when that provider's genuine image is resident in genuine/build/ (EUSER is
# the prebuilt resident image and is always bound).
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("cone", CONE / "eabi" / "CONEU.DEF"),
    ("eikcore", UIKON / "eabi" / "EIKCOREU.DEF"),
    ("bafl", REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
     "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("centralrepository", PDATA / "persistentstorage" / "centralrepository" /
     "eabi" / "CENTRALREPOSITORYU.DEF"),
    ("featmgr", PDATA / "featuremgmt" / "featuremgr" / "eabi" / "featmgru.def"),
    ("fntstr", TXTLOC / "fontservices" / "fontstore" / "eabi" / "fntstr2U.def"),
    ("cdlengine", UIRES / "layouts" / "cdl" / "CdlEngine" / "EABI" /
     "CdlEngineU.DEF"),
    ("fontutils", FONTUTILS / "EABI" / "FONTUTILSU.DEF"),
]
ALWAYS_RESIDENT = {"euser"}

DLL_ENTRY_STUB = """\
/* Generated by build_fontprovider.py: DLL entry stub.  An E32 DLL has no
   process entry point and this one needs none (it exports font-provisioning
   functions and nothing runs at load time); the E32 header's entry offset
   must still point at valid code, so it points here. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_HEADER = """\
/* Generated by build_fontprovider.py: PE2 import thunks (one per import slot).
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


def compile_one(src, obj, incs, defines, flags, force_include=None):
    if src.suffix in (".S", ".s"):
        cmd = ["gcc", "-m32", "-c", str(src), "-o", str(obj)]
    else:
        cmd = [gb.compiler_for(src)] + flags
        if force_include is not None:
            cmd += [f"-include{force_include}"]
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
    in genuine/build/.  Anything else falls through to the port stubs."""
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
    body = [f"/* Generated by build_fontprovider.py: zero-returning port stubs"
            f" for {module}.  These are genuine *imports* of the upstream"
            f" source whose provider image does not exist in this workspace"
            f" yet, never exports and never font data.  Manifest:"
            f" obj/{module}_stubs.json. */\n"
            f".section .text\n"]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    return "".join(body)


def build_module(name, mod, compile_only=False):
    incs = [INC_GEN] + [INC_GEN / sub for sub in CASEFOLD_DIRS if sub] + \
        list(gb.GENUINE_INCLUDES) + [IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES)
    # EKA2 drops the #ifndef EKA2 E32Dll(TDllReason) block the E32 DLL ABI
    # does not use (same define set genuine/avkon/build_akninit.py adds);
    # -fpermissive: the genuine headers use the pre-C++11 "extra
    # qualification" member spelling (AknFontId.h), the same flags
    # genuine/avkon/build_avkon.py compiles the same headers with.  The
    # bldvariant.hrh port substitute (feature ids <featmgr.h> names) is
    # force-included, exactly the avkon prefix-header role.
    defines += ["EKA2"]
    flags = list(gb.COMPILE_FLAGS) + ["-Wno-narrowing", "-fpermissive"]
    force_include = IMPORTS / "inc" / "bldvariant.hrh"
    allsrcs = list(mod["sources"]) + list(mod.get("glue", []))
    for src in allsrcs:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")
    objs = []
    for i, src in enumerate(allsrcs):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        objs.append(compile_one(src, obj, incs, defines, flags,
                                force_include))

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
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")
    (OBJ / f"{name}_imports.json").write_text(json.dumps(
        {"module": name,
         "imports": [{"symbol": s, "provider": p, "ordinal": o}
                     for s, p, o in imports]}, indent=1) + "\n")
    if compile_only:
        return None
    return link_and_pack(name, mod, objs, imports, stubs)


def link_and_pack(name, mod, objs, imports, stubs):
    # -- exports --------------------------------------------------------------
    # Positional slots per the genuine EABI def.  A slot may be trapped ONLY
    # when the def itself marks that ordinal ABSENT: anything else with no
    # compiled source stops the build, so an ordinal can never be filled with
    # something that merely looks genuine.  (Neither font def has ABSENT
    # slots; the policy is kept because it is the pipeline's contract.)
    exports = gb.parse_def(mod["def"])
    defined = nm_set("--defined-only", *[str(o) for o in objs])
    missing = [(ordinal, exp) for ordinal, exp in exports
               if exp not in defined]
    if missing:
        raise SystemExit(f"[{name}] .def exports with no source (refusing "
                         f"to emit a stub or trap export): {missing}")

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    if run("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)).returncode:
        raise SystemExit(f"[{name}] export pad asm failed")
    extra_objs = [pad_obj]

    if stubs:
        stubs_file = IMPORTS / f"{name}_stubs.S"
        stubs_file.write_text(stub_body(name, sorted(stubs)))
        extra_objs.append(write_asm(stubs_file, stubs_file.read_text()))
    else:
        for stale in (IMPORTS / f"{name}_stubs.S",
                      IMPORTS / f"{name}_stubs.o"):
            if stale.exists():
                stale.unlink()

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

    script = HERE / "link_dll_fontprovider.ld"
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
    # Neither MMP carries EPOCHEAPSIZE/EPOCSTACKSIZE: keep the E32 defaults
    # (4096 / 1048576 / 8192), exactly as pack_multi stamps them.
    print(f"[{name}] imports={len(imports)} exports={len(targets)} "
          f"iat={iat_start:#x}")
    for sym, provider, ordinal in imports:
        print(f"  import {provider} @{ordinal} {sym}")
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
                    help="build only this image (repeatable; default all, "
                         "fontutils before fontprovider so the sibling "
                         "provider is resident when fontprovider binds)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    modules = args.module or ["fontutils", "fontprovider"]
    OBJ.mkdir(parents=True, exist_ok=True)
    IMPORTS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    all_sources = [s for m in MODULES.values() for s in m["sources"]]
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
