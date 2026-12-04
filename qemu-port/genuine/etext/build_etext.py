#!/usr/bin/env python3
"""build_etext.py -- build the GENUINE ETEXT.DLL, FORM.DLL, TAGMA.DLL and
FIELD.DLL (text layout stack) as PE2 E32 images.

Sources are the unmodified upstream files named by the real MMPs in
upstream-symbian/oss.FCL.sf.os.textandloc/textrendering (read-only, never
written):

  texthandling/group/ETEXT.MMP
      target etext.dll, UID 0x1000008D/0x10003A1C, sourcepath ../stext
      20 sources, exports eabi/ETEXTU.def (394 entries, Itanium-mangled)
  textformatting/group/FORM2.MMP
      target form.dll, UID 0x1000008D/0x10003B27, sourcepath ../tbox
      12 sources, exports eabi/FORMU.def (321 entries, includes ABSENT spares)
  textformatting/group/TAGMA.MMP
      target tagma.dll, UID 0x1000008D/0x1000569F, sourcepath ../tagma
      19 sources, exports eabi/tagmaU.def
      (built here because FORM2.MMP links tagma.lib: the genuine FORM.DLL
      imports tagma by ordinal, so the genuine TAGMA.DLL has to exist;
      no substitute is invented)
  texthandling/group/FIELD.MMP
      target field.dll, UID 0x1000008D/0x10003A1B, sourcepath ../sfields
      8 sources, exports eabi/FIELDU.DEF
      (built here because ETEXT.MMP links field.lib: CTextField lives in
      field.dll, the genuine ETEXT.DLL imports it by ordinal)

The DLLs EIKDLG currently stubs are ETEXT and FORM; EIKDLG's owners wire
these images in as providers -- nothing outside genuine/etext/ is touched.

Conventions (compile flags, define set, casefold include tree, two-pass
exports+imports link, PE2 packing, e32read validation) come from
tools/genuine_build.py and genuine/bafl/build_bafl.py; PE2 packing with N
provider blocks is genuine/pack_multi.py.

Linked libraries the MMPs name are built as GENUINE sibling modules here
(FIELD.DLL -- CTextField, ETEXT.MMP's field.lib; TAGMA.DLL -- FORM2.MMP's
tagma.lib; LINEBREAK.DLL -- TAGMA/FORM's linebreak.lib, from
fontservices/textbase/group/LineBreak.mmp).  A genuine source that is absent
is reported and trapped, never invented.

Usage (from qemu-port/):
  python3 genuine/etext/build_etext.py
  python3 genuine/etext/build_etext.py --module etext --compile-only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/etext
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
TH = TXTLOC / "textrendering" / "texthandling"
TF = TXTLOC / "textrendering" / "textformatting"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
STORE = PDATA / "persistentstorage" / "store"
GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
BITGDI = GRAPH / "graphicsdeviceinterface" / "bitgdi"
SCDV = GRAPH / "graphicsdeviceinterface" / "screendriver"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
WSERV = GRAPH / "windowing" / "windowserver"
FNTSTR = TXTLOC / "fontservices" / "fontstore"
CHARCONV = TXTLOC / "charconvfw" / "charconv_fw"
APPUTILS = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
            "lowlevellibsandfws" / "apputils")
ECOM = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
        "lowlevellibsandfws" / "pluginfw" / "Framework")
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
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (loader import-DLL ceiling)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- casefold include tree -------------------------------------------------
# The genuine sources spell includes case-insensitively (<TXTETEXT.H>,
# <frmtlay.h>) exactly as genuine/gdi/build_gdi.py handles; the epoc32/include
# layout is reconstructed as a symlink tree (generated, never committed).  The
# components' own headers (txtetext.h, frmtlay.h, tagma.h, ...) come from the
# GENUINE upstream inc trees.
CASEFOLD_DIRS = {
    "": [TH / "inc", TH / "stext", TH / "sfields",
         TF / "inc", TF / "tbox", TF / "tagma",
         GDI / "inc", GDI / "lookuptable", BITGDI / "inc", SCDV / "inc",
         FBS / "inc",
         WSERV / "inc", CHARCONV / "inc",
         # genuine bafl headers (babitflags.h et al, pulled in by w32std.h)
         APPUTILS / "inc",
         # Genuine fontstore headers shadow any substitute fntstore.h so
         # references mangle to the exact fntstr2U.def names FNTSTR.DLL
         # exports (same reasoning as genuine/gdi/build_gdi.py).
         FNTSTR / "inc",
         EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
         KH / "halservices" / "hal" / "inc",
         KH / "userlibandfileserver" / "fileserver" / "inc",
         IMPORTS / "inc"],
    # Genuine stream-store headers (estor's own INC tree, UPPERCASE) under a
    # store/ subdir, the layout genuine/estor/build_estor.py uses -- etext's
    # CPlainText stream persistence needs them, and they keep the s32*
    # references mangled to the exact estor3.def names ESTOR.DLL exports.
    "store": [STORE / "INC"],
    # <graphics/gdi/...> style includes, the layout genuine/gdi/build_gdi.py
    # reconstructs
    "graphics": [GDI / "inc", FBS / "inc", BITGDI / "inc", SCDV / "inc",
                 GDI / "lookuptable", FNTSTR / "inc", WSERV / "inc",
                 # genuine layout: wserv/inc/Graphics/windowserverconstants.h
                 WSERV / "inc" / "Graphics"],
    "graphics/gdi": [GDI / "inc"],
    "graphics/fbs": [FBS / "inc"],
    "graphics/bitgdi": [BITGDI / "inc"],
    "graphics/wserv": [WSERV / "inc"],
    "bitgdi": [BITGDI / "inc"],
    # <ecom/ecom.h>: the genuine ECOM plugin-framework header (ECOM.DLL is a
    # built resident image in this port)
    "ecom": [ECOM / "inc"],
}

# --- per-module build descriptions (straight from the MMPs) ----------------
MODULES = {
    # texthandling/group/ETEXT.MMP
    "etext": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x10003A1C,
        "def": TH / "eabi" / "ETEXTU.DEF",
        "rtti": False,
        "srcsets": [
            (TH / "stext", ["TXTETEXT.CPP", "TXTGLOBL.CPP", "TXTRICH.CPP",
                            "TXTRTSTR.CPP", "TXTINDEX.CPP", "TXTIXSTR.CPP",
                            "TXTFMSTM.CPP", "TXTFRMAT.CPP", "TXTFMLYR.CPP",
                            "TXTSCAN.CPP", "TXTPLAIN.CPP", "TXTUTIL.CPP",
                            "TXTSTYLE.CPP", "TXTRTFLD.CPP", "TXTRTMAP.CPP",
                            "TXTFEP.CPP", "Txtparse.cpp", "ParseLst.cpp",
                            "MParser.cpp", "TxtWriter.cpp"]),
        ],
        "defines": [],
        "incs": [TH / "inc", TH / "stext", TH / "traces"],
    },
    # textformatting/group/FORM2.MMP
    "form": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x10003B27,
        "def": TF / "eabi" / "FORMU.DEF",
        "rtti": False,
        "srcsets": [
            (TF / "tbox", ["CARET.CPP", "FRMDRAW.CPP", "FRMFRAME.CPP",
                           "FRMPAGE.CPP", "FormLinePag.cpp", "FRMPRINT.CPP",
                           "FRMSCRND.CPP", "FRMTVIEW.CPP", "FRMVIS.CPP",
                           "FRMPARAM.CPP", "FORMUTIL.CPP", "LAYEMU.CPP"]),
        ],
        "defines": [],
        "incs": [TF / "inc", TF / "tbox", TF / "traces"],
        # linebreak.lib: FORM needs a single MLineBreaker entry point.  The
        # genuine LINEBREAK.DLL is built here too, but FORM's ten provider
        # blocks would exceed KE32MaxImportDlls=9 (variant/qemu_variant.h),
        # so per the genuine/gdi/build_gdi.py precedent the linked library's
        # GENUINE source (the same LineBreak.cpp/LinebreakComplex.cpp gdi
        # compiles in) is compiled into FORM instead of imported.
        "extra": [GDI / "sgdi" / "LineBreak.cpp",
                  GDI / "sgdi" / "LinebreakComplex.cpp"],
    },
    # textformatting/group/TAGMA.MMP (linked by FORM2.MMP as tagma.lib)
    "tagma": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x1000569F,
        "def": TF / "eabi" / "tagmaU.def",
        "rtti": False,
        "srcsets": [
            (TF / "tagma", ["TMCODE.CPP", "TMFORWRD.CPP", "TMGLYPH.CPP",
                            "TMINTERP.CPP", "TMLAYOUT.CPP", "TMSOURCE.CPP",
                            "TMTEXT.CPP", "tmeditor.cpp", "TMFORMAT.CPP",
                            "TmEntry.cpp", "TmHighlightSource.cpp",
                            "TmChunkInterp.cpp", "TmTextDrawExt.cpp",
                            "tmreformat.cpp", "TmBufferBase.cpp",
                            "TBidirectionalEndofLineContext.cpp",
                            "TmChunk.cpp", "TmLine.cpp", "TmFormatContext.cpp"]),
        ],
        "defines": [],
        "incs": [TF / "inc", TF / "tagma", TF / "traces"],
    },
    # fontservices/textbase/group/LineBreak.mmp (linked by TAGMA.MMP and
    # FORM2.MMP as linebreak.lib)
    "linebreak": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x101F747F,
        "def": TXTLOC / "fontservices" / "textbase" / "eabi" / "LineBreakU.def",
        "rtti": False,
        "srcsets": [
            (TXTLOC / "fontservices" / "textbase" / "sgdi",
             ["LineBreak.cpp", "LinebreakComplex.cpp"]),
        ],
        "defines": [],
        "incs": [TXTLOC / "fontservices" / "textbase" / "sgdi",
                 GDI / "inc"],
    },
    # texthandling/group/FIELD.MMP (linked by ETEXT.MMP as field.lib)
    "field": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x10003A1B,
        "def": TH / "eabi" / "FIELDU.DEF",
        "rtti": False,
        "srcsets": [
            (TH / "sfields", ["FLDARRAY.CPP", "FLDBASE.CPP", "FLDBLTIN.CPP",
                              "FLDINFO.CPP", "FLDNUMS.CPP", "FLDSET.CPP",
                              "FLDSTRM.CPP", "FLDUTIL.CPP"]),
        ],
        "defines": [],
        "incs": [TH / "inc", TH / "sfields"],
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
    ("estor", PDATA / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("ws32", WSERV / "eabi" / "WS322U.DEF"),
    ("fntstr", FNTSTR / "eabi" / "fntstr2U.def"),
    # charconv: no CHARCONV.DLL image is built in this port yet; the genuine
    # ETEXT.DLL imports CCnvCharacterSetConverter by charcou.def ordinal and
    # the eikdlg owners' wiring decides the resident image (as with every
    # provider here).
    ("charconv", CHARCONV / "eabi" / "charcou.def"),
    # Sibling images built by this script: the genuine ETEXT.DLL imports
    # field.dll (CTextField lives there), the genuine FORM.DLL imports
    # etext.dll and tagma.dll -- by .def ordinal, like any genuine client.
    ("etext", TH / "eabi" / "ETEXTU.DEF"),
    ("tagma", TF / "eabi" / "tagmaU.def"),
    ("field", TH / "eabi" / "FIELDU.DEF"),
    ("linebreak", TXTLOC / "fontservices" / "textbase" / "eabi" /
     "LineBreakU.def"),
]

# PE2 provider blocks per image: the live loader ceiling from tools/elf2e32.py
# (raised 9→16; variant/qemu_variant.h KE32MaxImportDlls matches).
MAX_PROVIDERS = K_MAX_IMPORT_DLLS

# Genuine export slots with no implementing source in this build.  Keeping
# the slot (trapped) preserves every later ordinal: with -fno-rtti the
# typeinfo objects the .def lists are emitted by RVCT but never by this
# toolchain (_ZTI/_ZTS).  _ZTV vtables are listed here too, but the trap
# loop only traps a _ZTV that has NO definition in the module objects --
# GCC emits weak vtables (vague linkage) in any TU that constructs the
# class, and a strong trap stub would preempt them (see link_and_pack).
# FORMU.def's ABSENT spare exports have no implementation anywhere by
# definition and are trapped the same way.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI", "_ZTS",               # typeinfo objects
    "_ZTV",                       # vtables
)


def trappable(symbol):
    return symbol.startswith(NO_SOURCE_TRAP_PREFIXES)


def def_absent_names(deff):
    """Names marked ABSENT in a .def: genuine spare exports that by
    definition have no implementation in ANY image; they are trapped so
    every later ordinal stays positionally correct."""
    out = set()
    for line in Path(deff).read_text(errors="replace").splitlines():
        code = line.split(";", 1)[0].strip()
        if "ABSENT" in code.split("@", 1)[-1].upper():
            name = code.rsplit("@", 1)[0].strip()
            if name:
                out.add(name)
    return out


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


def provider_exports():
    """[(key, {mangled name: 1-based ordinal})] for every importable provider."""
    out = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        out.append((key, {name: ordinal for ordinal, name in gb.parse_def(deff)}))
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
/* Generated by build_etext.py: image entry stub.  A DLL's real work is done
   on demand from its exported functions. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_etext.py: PE2 import thunks (one per import slot). */
.section .text
"""


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    r = run("gcc", "-m32", "-c", str(path), "-o", str(obj))
    if r.returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def module_sources(name, mod):
    sources = []
    for base, names in mod["srcsets"]:
        sources += [base / n for n in names]
    sources += mod.get("extra", [])
    sources += sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(
                f"[{name}] genuine source ABSENT: {src} -- reporting, not "
                f"inventing a substitute")
    return sources


def build_module(name, mod, euser, compile_only=False):
    incs = [INC_GEN, INC_GEN / "store"] + list(mod["incs"]) + \
        list(gb.GENUINE_INCLUDES) + [IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    flags = list(gb.COMPILE_FLAGS)
    if mod.get("rtti"):
        flags = [f for f in flags if f != "-fno-rtti"] + ["-frtti"]
    sources = module_sources(name, mod)
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines, flags)
        objs.append(obj)

    undef = undefined_in(objs) - defined_symbols(objs) - {"__divdi3"}
    providers = provider_exports()
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym in euser:
            imports.append((sym, "euser", euser[sym]))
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
    dist = {}
    for _, provider, _ in imports:
        dist[provider] = dist.get(provider, 0) + 1
    print(f"[{name}] providers: " +
          ", ".join(f"{p}:{n}" for p, n in sorted(dist.items())))
    if len(dist) > MAX_PROVIDERS:
        raise SystemExit(f"[{name}] {len(dist)} PE2 provider blocks > "
                         f"{MAX_PROVIDERS} (KE32MaxImportDlls)")
    return link_and_pack(name, mod, objs, imports, incs, defines, flags)


def link_and_pack(name, mod, objs, imports, incs, defines, flags):
    # -- exports ---------------------------------------------------------------
    exports = gb.parse_def(mod["def"])
    mapping = dict(mod.get("export_map", {}))
    absent = def_absent_names(mod["def"])
    defined = defined_symbols(objs)
    traps, fatal = [], []
    for ordinal, exp in exports:
        # ABSENT spare exports and _ZTI/_ZTS typeinfo objects keep their
        # ordinal positionally correct as trap stubs that panic with the
        # .def ordinal -- but only when this module's objects do not
        # define the symbol.  _ZTV vtables of this -fno-rtti toolchain
        # ARE emitted (weak, vague linkage, in .rodata._ZTV* inside the
        # pre-IAT text region) in any TU that constructs the class, even
        # where the .def lists the slot NONAME ABSENT (RVCT never
        # exported them).  A trapped _ZTV defines a STRONG stub that
        # preempts the weak genuine vtable at link time, so in-module
        # ctors store vptr = stub+8 and the first virtual call jumps
        # through the stub's `jmp` immediate (the EikAppUiServerThread
        # #PF, eip 0xE9000001 via _ZTV11CParaFormat).  A definition in
        # `objs` is exported for real instead: the ordinal keeps its
        # slot either way, and a NONAME ABSENT slot has no legal
        # importer to surprise.
        if (exp in absent or trappable(exp)) and exp not in defined:
            traps.append((ordinal, exp))
            continue
        if mapping.get(exp, exp) not in defined:
            fatal.append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap policy: "
                         f"{fatal[:6]}")
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap policy: "
                         f"{fatal[:6]}")
    extra_objs = []
    if traps:
        body = ["/* Generated by build_etext.py: unimplemented genuine export "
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
    print(f"[{name}] providers: " +
          ", ".join(f"{p}:{len(o)}" for p, o in blocks))

    script = mod.get("link_script") or HERE / "link_dll_etext.ld"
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

    modules = args.module or ["etext", "form", "tagma", "field", "linebreak"]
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
