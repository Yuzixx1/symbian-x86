#!/usr/bin/env python3
"""build_cdlengine.py -- build the GENUINE CDL engine as a PE2 E32 image
(CDLENGINE.DLL) plus the genuine AknLayout2 CDL packages it serves.

Sources, all READ-ONLY upstream:

  * The client-side CDL engine, exactly the files
    upstream-symbian/oss.FCL.sf.mw.uiresources/layouts/cdl/CdlEngine/group/
    CdlEngine.mmp names (src/*.cpp, 10 files).  Eight compile unmodified.
    Two are port-owned copies under cdl/src/ (see their file headers):
      - CdlLibrary.cpp: the ECOM transport RCdlLibrary::CdlLoad uses to obtain
        a package's SCdlMain is replaced by the compiled-in genuine package
        tables, because ECOMSERVER.E32's registration-resource scan is an
        announced KErrNotSupported stub in this tree (genuine/ecom/imports/
        bafl_stub.cpp, owned by the ecom chunk) and its registry is empty.
      - CdlClient.cpp: the genuine __CDLSERVER_NO_PROCESSES__ thread-mode
        server start is selected (the macro the genuine emulator build
        defines); the single RLibrary.Load("CdlServer.dll") line -- which
        needs the !Loader server thread this port does not run -- is replaced
        by a call to the genuine in-image WinsMain().
  * The server side, exactly the files CdlServer/group/CdlServer.mmp names
    (CdlServer.cpp CdlSession.cpp CdlStart.cpp CdlEcomReg.cpp), byte-genuine,
    compiled with __CDLSERVER_NO_PROCESSES__ so the client starts it as a
    thread of the first CDL client's process (the genuine emulator
    configuration; the engine's TLS is keyed per thread through this image's
    imports/port_shims.cpp Dll::Tls shim).  Its ECOM package watcher runs
    unmodified against genuine ECOM.DLL; with the port's empty ECOM registry
    it enumerates zero packages and the direct package loads carry the data.
  * The genuine compiled layout packages, from the unmodified cdlcompilertool
    output this tree ships:
      - 0x10281f13 "LayoutInst_Nhd": every source Nhd_akn_app/layoutinst_nhd.mmp
        names (the Elaf/Abrw/Apac NHD portrait + landscape packs, the scalable
        AvKon/Apps instances, CdlFontInst_nhd, displaylayoutmetricsinst_Nhd)
        plus the genuine decode library the mmp's last SOURCE line names
        (layouts/aknlayout2/DecodeLib/AknLayout2ScalableDecode.cpp; the mmp's
        ../../decodelib/ path does not exist in this tree -- the same
        substitution the existing genuine/aknlayout2 builder makes).
      - 0x101fe2aa: every source layouts/aknlayout2/generated/layoutinst.mmp
        names (the Adaptation_Layer_* instances for AknLayout/AknApacLayout/
        AppLayout/AppApacLayout/SkinLayout, the LayoutMetaData_* instances)
        plus the decode libraries its LIBRARY lines name, compiled in by the
        aplist APMIME precedent (DecodeLib/AknLayout2AdaptationDecode.cpp,
        src/AknLayout2Adaptation.cpp, src/AknLayout2.cpp,
        src/aknlayout2hierarchy.cpp).

    The two plugins share one image only because this is one image: upstream
    keeps each in its own DLL where the generated package-table names
    (KCdlData/_KCdlData_array/KCdlMainExport/ImplementationGroupProxy) cannot
    collide.  They are renamed per package with -D macros at compile time
    (CDL_ARRAY_START/END keep their _KCdlData_array spelling consistent
    inside the macro pair; KCdlMainExport and ImplementationGroupProxy are
    plain symbols), symbol-level only, no byte of data touched; the glue table
    in cdl/src/CdlLibrary.cpp references the renamed KCdlMainExport of each
    package.

Exports are the genuine EABI/CdlEngineU.DEF (117 positional slots), built with
-frtti so the typeinfo/vtable slots the def names are genuine objects exactly
as the reference build emitted them.

Providers (PE2 import blocks, genuine eabi defs): euser, efsrv, bafl, ecom,
aknlayout2scalable.  What runs where (one boot): the first CDL client call in
a process creates the genuine client engine (CdlEngine::CreateCdlEngineL),
whose ConstructL starts the genuine thread-mode server; customisation
instances load client-side through CCdlCustomisationStack/CCdlDllInstance with
the genuine ref names the genuine server generates (CdlEcomReg.cpp
CCdlEcomWatcher::ImplFileName: "%S%08x.dll").
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent           # genuine/akngraphics/cdl
PORT = HERE.parent.parent.parent                 # qemu-port
REPO = PORT.parent
UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
CDL = UIRES / "layouts" / "cdl"
AKN = UIRES / "layouts" / "aknlayout2"

NAME = "cdlengine"
ENGINE_SRC = CDL / "CdlEngine" / "src"
ENGINE_INC = CDL / "CdlEngine" / "inc"
SERVER_SRC = CDL / "CdlServer" / "src"
SERVER_INC = CDL / "CdlServer" / "inc"
CDL_PUB = UIRES / "uiresources_plat" / "cdl_api" / "inc"
CDL_DEFS = CDL / "inc"
NHD = AKN / "generated" / "Nhd4_akn_app"
GEN = AKN / "generated"
ECOM_INC = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
            "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc")
BAFL_INC = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
            "lowlevellibsandfws" / "apputils" / "inc")
AVKON_DEF_INC = (REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui" /
                 "classicui_plat" / "ui_framework_definitions_api" / "inc")

OBJ = HERE / "obj"
IMPORTS = HERE / "imports"        # this image's own shims (port-owned)
OUT = PORT / "genuine" / "build"
IAT_ALIGN = 16
CODE_BASE = 0x400000

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import pack_multi                     # noqa: E402  (PE2 packer)
import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

UID2 = 0x1000008D
UID3 = 0x101F8243                     # CdlEngine.mmp: UID 0x1000008D 0x101f8243
DEF_FILE = CDL / "CdlEngine" / "EABI" / "CdlEngineU.DEF"

# The genuine emulator-mode server macro (CdlClientServer.h defines it for
# __WINS__ && !EKA2; this port reproduces that configuration deliberately --
# see cdl/src/CdlClient.cpp's header).  EKA2 itself is the genuine build
# macro for every EKA2 target: the CDL sources' `#ifndef EKA2` EKA1 leftover
# (an E32Dll(TDllReason) definition, no such concept in EKA2 headers) compiles
# out with it, exactly as the reference EKA2 build did.
SERVER_MACRO = "__CDLSERVER_NO_PROCESSES__"
BASE_EXTRA_DEFINES = ["EKA2"]

# Per-package -D renames for the generated package-table globals (see the
# module docstring).  Applied to the two package source sets only.
# __X86GCC__ selects TFuncPtr for TProxyNewLPtr in ecom/implementationproxy.h
# -- the ABI the generated initialisers are written for; the same define
# genuine/aknlayout2/build_aknlayout2.py:DEFINES compiles the same sources with.
NHD_DEFINES = ["-DKCdlData=KCdlData_10281f13",
               "-D_KCdlData_array=_KCdlData_array_10281f13",
               "-DKCdlMainExport=KCdlMainExport_10281f13",
               "-DImplementationGroupProxy=ImplementationGroupProxy_10281f13",
               "-D__X86GCC__"]
ADAPT_DEFINES = ["-DKCdlData=KCdlData_101fe2aa",
                 "-D_KCdlData_array=_KCdlData_array_101fe2aa",
                 "-DKCdlMainExport=KCdlMainExport_101fe2aa",
                 "-DImplementationGroupProxy=ImplementationGroupProxy_101fe2aa",
                 "-D__X86GCC__"]

NHD_MMP = NHD / "layoutinst_nhd4.mmp"
ADAPT_MMP = GEN / "layoutinst.mmp"

# decode libraries the mmps link (aknlayout2.lib / aknlayout2adaptation.lib /
# aknlayout2scalable.lib): the genuine sources compiled in (APMIME precedent),
# except aknlayout2scalable which is a genuine resident image already
# (genuine/build/AKNLAYOUT2SCALABLE.DLL) and is imported via its provider def.
DECODE_SOURCES = [
    AKN / "DecodeLib" / "AknLayout2ScalableDecode.cpp",
    # AknLayout2AdaptationDecode.cpp is already a SOURCE line of
    # layoutinst.mmp (the adapt group compiles it); compiling it a second
    # time here only produced duplicate definitions of every
    # AknLayoutAdaptationDecode::* body at link time.
    AKN / "src" / "AknLayout2Adaptation.cpp",
    AKN / "src" / "AknLayout2.cpp",
    AKN / "src" / "aknlayout2hierarchy.cpp",
]

# Provider .def files, in import-block resolution order (the aplist
# build_aplist.py rule: ordinals come from the same distribution's def).
PROVIDER_DEFS = [
    ("euser", REPO / "kernelhwsrv" / "kernel" / "eka" / "bx86gcc" / "euseru.def"),
    ("efsrv", REPO / "kernelhwsrv" / "userlibandfileserver" / "fileserver" /
     "eabi" / "efsrvu.def"),
    ("bafl", (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
              "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF")),
    ("ecom", (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
              "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" /
              "EComu.def")),
    ("aknlayout2scalable",
     AKN / "EABI" / "AknLayout2ScalableU.DEF"),
]

NO_SOURCE_TRAP_PREFIXES = ("_ZTI", "_ZTS", "_ZTV")

ENTRY_STUB = """/* Generated by genuine/akngraphics/cdl/build_cdlengine.py: DLL entry
   stub.  The genuine CDLENGINE.DLL is a resident DLL with no E32Dll entry of
   its own (CdlEngine.mmp declares TARGETTYPE DLL and no entrypoint). */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""


def run(*args, echo=True):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)   # harness libstdc++ breaks host g++
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and echo:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def mmp_sources(mmp):
    """Parse the MMP SOURCE/SOURCEPATH lines -> resolved source paths."""
    sources = []
    sourcepath = mmp.parent
    for raw in mmp.read_text(errors="replace").splitlines():
        code = raw.split("//", 1)[0].strip()
        if not code:
            continue
        upper = code.upper()
        if upper.startswith("SOURCEPATH"):
            sourcepath = (mmp.parent / code.split(None, 1)[1].strip())
        elif upper.startswith("SOURCE"):
            for tok in code.split()[1:]:
                sources.append((sourcepath / tok).resolve())
    return sources


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    entsize, shnum, shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * entsize)
                for i in range(shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strsec = sections[sec[6]]
        strings = blob[strsec[4]:strsec[4] + strsec[5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH",
                                                                 raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                                "replace")
            if name and shndx:
                result[name] = (value, shndx)
    return result


def text_end(elf):
    """End of .text as a code-relative offset (ELF vaddr - CODE_BASE)."""
    blob = elf.read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + 40 * i)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections
                if names[s[0]:].split(b"\0", 1)[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def nm_set(*args):
    r = run("nm", *args)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def libgcc():
    return Path(run("gcc", "-m32", "-print-libgcc-file-name",
                    echo=False).stdout.strip())


def def_entries(path):
    """[(ordinal, name, absent)] from the genuine .def EXPORTS section."""
    entries = []
    in_exports = False
    for lineno, line in enumerate(Path(path).read_text(errors="replace").splitlines(), 1):
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        if code.upper().startswith("EXPORTS"):
            in_exports = True
            continue
        if not in_exports:
            continue
        m = gb.DEF_LINE_RE.match(code)
        if not m:
            raise SystemExit(f"{path}:{lineno}: unparseable EXPORTS line: {code!r}")
        fields = code.split()
        entries.append((int(m.group("ord")), m.group("name"),
                        "ABSENT" in fields))
    entries.sort(key=lambda e: e[0])
    if not entries:
        raise SystemExit(f"no exports parsed from {path}")
    return entries


def compile_one(src, obj, incs, defines, extra):
    cc = "g++" if src.suffix.lower() in (".cpp", ".cc", ".cxx") else "gcc"
    cmd = [cc] + gb.COMPILE_FLAGS + list(extra)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")


def build(compile_only=False):
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    incs = [IMPORTS / "inc",
            # owned substitutes from the aknlayout2scalable chunk (read-only
            # reuse): AknLayoutByteCodes.h -- the upstream CDL gencode step's
            # output, not checked in, the same copy build_aknlayout2scalable.py
            # compiles AknLayout2Scalable.cpp with
            PORT / "genuine" / "aknlayout2scalable" / "imports" / "inc",
            HERE / "geninc",
            ENGINE_INC, SERVER_INC, SERVER_SRC, CDL_PUB, CDL_DEFS,
            NHD, GEN, NHD / "generated_inc", AKN / "generated_inc",
            AKN / "DecodeLib", AKN / "src",
            UIRES / "uiresources_plat" / "layout_data_api" / "inc",
            UIRES / "uiresources_plat" / "layout_system_private_api" / "inc",
            UIRES / "uiresources_pub" / "layout_id_definitions_api" / "inc",
            BAFL_INC, ECOM_INC, AVKON_DEF_INC,
            PORT / "genuine" / "avkon" / "inc",
            PORT / "genuine" / "gdi" / "inc",
            PORT / "genuine" / "gdi" / "imports" / "inc",
            REPO / "kernelhwsrv" / "userlibandfileserver" / "fileserver" / "inc",
            REPO / "kernelhwsrv" / "kernel" / "eka" / "include",
            REPO / "kernelhwsrv" / "kernel" / "eka" / "euser",
            REPO / "kernelhwsrv" / "kernel" / "eka" / "euser" / "epoc",
            PORT / "build" / "export", PORT / "inc",
            ] + list(gb.GENUINE_INCLUDES) + [
            # the aknlayout2 chunk's casefold include tree, LAST so its
            # bundled substitutes never shadow a real header (read-only
            # reuse, the same reuse build_aknlayout2.py's INC_GEN gives the
            # packs): cdlfont.cdl.custom.h and the other exported CDL
            # common/custom headers cdlfontinst_nhd.h includes
            PORT / "genuine" / "aknlayout2" / "inc",
            ]
    base_defines = list(gb.GENUINE_DEFINES) + [SERVER_MACRO] + BASE_EXTRA_DEFINES

    port_overrides = {"CdlLibrary.cpp": HERE / "src" / "CdlLibrary.cpp",
                      "CdlClient.cpp": HERE / "src" / "CdlClient.cpp",
                      "CdlStart.cpp": HERE / "src" / "CdlStart.cpp"}

    groups = [
        # (label, paths, defines)
        ("engine", [ENGINE_SRC / f for f in
                    (HERE / "portsrc" / "CCdlEngine_port.cpp", "CdlChangeObserver.cpp",
                     "CdlContainers.cpp", HERE / "portsrc" / "CdlCustomisation_port.cpp",
                     HERE / "portsrc" / "CdlEngine_port.cpp", "CdlExplorer.cpp", "CdlRefs.cpp",
                     "CdlUserPackageExplorer.cpp", "CdlClient.cpp",
                     "CdlLibrary.cpp")], []),
        ("server", [SERVER_SRC / f for f in
                    ("CdlServer.cpp", "CdlSession.cpp", "CdlStart.cpp",
                     HERE / "portsrc" / "CdlEcomReg_port.cpp")], []),
        ("nhd", [s for s in mmp_sources(NHD_MMP)
                 if s.suffix.lower() == ".cpp"
                 and "decodelib" not in str(s.parent).lower()] +
                [AKN / "DecodeLib" / "AknLayout2ScalableDecode.cpp"],
         NHD_DEFINES),
        ("adapt", [s for s in mmp_sources(ADAPT_MMP)
                   if s.suffix.lower() == ".cpp"],
         ADAPT_DEFINES),
        ("decode", [s for s in DECODE_SOURCES
                    if "ScalableDecode" not in s.name], []),
    ]
    for label, paths, _ in groups:
        for p in paths:
            p = Path(port_overrides.get(p.name, p))
            if not p.exists():
                raise SystemExit(f"missing source: {p}")

    # Per-group include prefixes.  The adapt group's sources include
    # generated_inc/aknlayoutscalable_avkon.cdl.h, whose sibling
    # aknlayoutscalable_avkon.cdl.common.h declares the full interface; the
    # Nhd pack dir earlier in `incs` carries an instance-scoped common.h of
    # the same name whose sig typedefs would be missed (the same pair both
    # dirs ship).  generated_inc must win for the adapt sources, exactly as
    # upstream's exported epoc32/include copy does.
    # aknlayout2hierarchy.cpp (decode group) includes
    # <aknlayoutscalable_avkon.cdl.h> / <aknlayoutscalable_apps.cdl.h>
    # explicitly, so it needs the same full-interface common.h the adapt
    # sources need.  Without this prefix Nhd/generated_inc (earlier in
    # `incs`) supplies an instance-scoped common.h with no T*_sig typedefs
    # or EApiId_* enums, and the generated inline wrappers fail with
    # thousands of "not declared in this scope" errors.
    group_inc_prefix = {"adapt": [AKN / "generated_inc"],
                        "decode": [AKN / "generated_inc"]}

    objs = []
    for label, paths, extra_defines in groups:
        group_incs = group_inc_prefix.get(label, []) + incs
        for i, src in enumerate(paths):
            src = Path(port_overrides.get(src.name, src))
            obj = OBJ / f"{NAME}_{label}_{src.stem}_{i}.o"
            print(f"[{NAME}] compile {label}/{src.name}", flush=True)
            compile_one(src, obj, group_incs, base_defines, extra_defines)
            if label == "decode" and src.name == "AknLayout2.cpp":
                # Upstream aknlayout2.dll and aknlayout2adaptation.dll each
                # define a file-local helper Panic(TLayoutPanic) with the same
                # mangled name.  Both are compiled into this one image, so
                # rename the helper in this object only (symbol-level, the
                # genuine body and all its internal call sites stay intact).
                if run("objcopy", "--redefine-sym",
                       "_Z5Panic12TLayoutPanic=_Z5Panic12TLayoutPanicAknLayout2",
                       str(obj)).returncode:
                    raise SystemExit(f"[{NAME}] objcopy rename failed: {obj}")
            objs.append(obj)
    for src in sorted(IMPORTS.glob("*.cpp")):
        obj = OBJ / f"{NAME}_shim_{src.stem}.o"
        print(f"[{NAME}] compile shim {src.name}", flush=True)
        compile_one(src, obj, incs, base_defines, [])
        objs.append(obj)

    undef = nm_set("-u", *objs) - nm_set("--defined-only", *objs)
    providers = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        providers.append((key, {n: o for o, n in gb.parse_def(deff)}))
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
    print(f"[{NAME}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    for s in stubs:
        print(f"    stub {s}")
    if compile_only:
        return None

    exports = def_entries(DEF_FILE)
    defined = nm_set("--defined-only", *objs)
    missing = [(o, n, ab) for o, n, ab in exports if n not in defined]
    traps = [(o, n, ab) for o, n, ab in missing
             if ab or n.startswith(NO_SOURCE_TRAP_PREFIXES)]
    fatal = [(o, n, ab) for o, n, ab in missing
             if not ab and not n.startswith(NO_SOURCE_TRAP_PREFIXES)]
    if fatal:
        raise SystemExit(f"[{NAME}] exports with no implementing symbol and "
                         f"no trap policy: {[(o, n) for o, n, _ in fatal][:8]}")

    extra_objs = []
    if traps:
        body = [f"/* Generated by build_cdlengine.py: unimplemented genuine "
                f"export slots. */\n.section .text\n"]
        seen = set()
        for ordinal, exp, _ in traps:
            if exp in seen:
                continue
            seen.add(exp)
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{NAME}_traps.S", "".join(body)))
    (OBJ / f"{NAME}_traps.json").write_text(json.dumps(
        {"module": NAME, "def": str(DEF_FILE),
         "trapped": [{"ordinal": o, "name": n, "absent": ab}
                     for o, n, ab in traps]}, indent=1) + "\n")
    print(f"[{NAME}] {len(traps)} export slot(s) trapped "
          f"({len(exports) - len(traps)} implement a genuine body)")

    stub_objs = []
    if stubs:
        body = ["/* Generated by build_cdlengine.py: link stubs for symbols "
                "the genuine CDL sources call but that no genuine object in "
                "this image or provider defines. */\n.section .text\n"]
        for sym in stubs:
            body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                        "    xor %eax, %eax\n    ret\n"
                        f".size {sym}, .-{sym}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        stub_objs.append(write_asm(OBJ / f"{NAME}_stubs.S", "".join(body)))
    (OBJ / f"{NAME}_stubs.json").write_text(json.dumps(
        {"module": NAME, "stubs": stubs}, indent=1) + "\n")

    pad = OBJ / f"{NAME}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{NAME}_export_pad.o"
    if run("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)).returncode:
        raise SystemExit(f"[{NAME}] export pad asm failed")

    entry_obj = write_asm(OBJ / f"{NAME}_entry.S", ENTRY_STUB)
    thunk_body = ["/* Generated by build_cdlengine.py: PE2 import thunks, one "
                  "per import slot. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / f"{NAME}_thunks.S", "".join(thunk_body))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402
    if len(blocks) > K_MAX_IMPORT_DLLS:
        raise SystemExit(f"[{NAME}] {len(blocks)} provider blocks exceed "
                         f"KE32MaxImportDlls={K_MAX_IMPORT_DLLS}")
    for key, ords in blocks:
        print(f"[{NAME}] import block {key}: {len(ords)} slot(s)")

    script = PORT / "genuine" / "aplist" / "link_dll_aplist.ld"
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj] + stub_objs + extra_objs

    # The compiled-in NHD/AknLayout packages put .text past the shared link
    # script's 0x500000 .data base.  pack_multi packs .text/.data by file
    # content, not by VMA, so the overlap is harmless here; tell ld not to
    # reject it (the aplist script is shared and cannot be widened for one
    # image).
    ld_no_overlap = "--no-check-sections"
    pass1 = OBJ / f"{NAME}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           ld_no_overlap, "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [str(libgcc())]
    if run(*ld1).returncode:
        raise SystemExit(f"[{NAME}] pass1 link failed")

    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{NAME}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots / {len(blocks)} provider(s))")

    elf = OBJ / f"{NAME}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           ld_no_overlap, "-o", str(elf)]
    # imports tuples are (symbol, provider, ordinal) -- unpack the symbol
    # FIRST, or every slot defsym is named after the provider key and the
    # final link fails with 194 "undefined reference to <sym>_slot".
    ld2 += [f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}"
            for k, (sym, _, _) in enumerate(imports)]
    ld2 += [str(o) for o in all_objs] + [str(libgcc())]
    if run(*ld2).returncode:
        raise SystemExit(f"[{NAME}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp, _ in exports:
        if exp not in symbols:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp!r} has no ELF "
                             f"symbol (not implemented, not trapped)")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{NAME}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=UID3))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, UID2, UID3,
                     uid_checksum(KDynamicLibraryUidValue, UID2, UID3))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / "CDLENGINE.DLL"
    out.write_bytes(blob)
    print(f"[{NAME}] exports={len(targets)} dir at code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()
    out = build(compile_only=args.compile_only)
    if out:
        r = run(sys.executable, PORT / "tools" / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"[{NAME}] e32read rejected {out}")
        print(f"[{NAME}] e32read OK: {out}")


if __name__ == "__main__":
    main()
