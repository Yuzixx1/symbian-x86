#!/usr/bin/env python3
"""build_homescreen.py -- build the GENUINE S60 homescreen content server as PE2 E32.

The homescreen's on-phone content/menu service from the unmodified upstream
sources in upstream-symbian/oss.FCL.sf.mw.homescreensrv/contentstorage
(read-only), named by the real MMPs of that package:

  group/camenusrv.mmp  TARGET camenuserver.exe  TARGETTYPE exe
                       UID 0x1000008C 0x20022F90   -> CAMENUSERVER.E32
                       E32Main -> RunCaServer (camenu.dll ord 1)
  group/camenu.mmp     TARGET camenu.dll        TARGETTYPE dll
                       UID 0x1000008D 0x20022F8D   -> CAMENU.DLL
                       deffile ../eabi/camenuu.def (27 positional exports)

CAMENU.DLL is the server body: casrv.cpp's RunCaServer() installs the
"!CaServer" active scheduler/server (casrvdef.h KCaServerName) behind
CAMENUSERVER's E32Main, exactly as the two MMPs split them.  cautils has no
MMP in this tree (it is a qmake-built helper DLL, contentstorage/cautils.pro);
its nine translation units are compiled in instead of imported -- the APMIME
precedent from genuine/aplist -- which keeps CAMENU inside the loader's 8
provider blocks without inventing a new image.

Exports come from the genuine EABI def the package ships (contentstorage/
eabi/camenuu.def).  The names are already Itanium-mangled GCC symbols, i.e.
exactly what this -m32 toolchain emits, so def-name -> ELF symbol is the
identity and the export directory is checked positionally by
tools/r1_genuine_homescreen_test.py.

Conventions (compile flags, define set, include roots, .def grammar,
CODE_BASE, two-pass IAT link, export pad) are inherited from
tools/genuine_build.py and genuine/aplist/build_aplist.py; PE2 packing with N
provider blocks is genuine/pack_multi.py.

Import stubs.  Dependencies the MMPs name that this tree has no body for are
declared in genuine/homescreen/imports/ -- substitute headers under imports/inc
(HB text resolver, XML engine DOM, MMF plugin resolver, usif SCR/SIF), stub
bodies in imports/*.cpp -- and every other undefined symbol is bound as a PE2
import to the provider whose genuine eabi .def exports it.  Nothing outside
genuine/homescreen/ is written.

Usage (from qemu-port/):
  python3 genuine/homescreen/build_homescreen.py                 # both images
  python3 genuine/homescreen/build_homescreen.py --module camenu
  python3 genuine/homescreen/build_homescreen.py --compile-only  # report stubs
"""
import argparse
import os
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/homescreen
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UPHS = REPO / "upstream-symbian" / "oss.FCL.sf.mw.homescreensrv"
UPAPP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
UPOS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
UPD = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
UPUI = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N provider blocks)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KExecutableImageUidValue, KImageDll,
)

CS = UPHS / "contentstorage"          # the contentstorage component tree
AARCH = UPAPP / "appfw" / "apparchitecture"
APPUTILS = UPOS / "lowlevellibsandfws" / "apputils" / "inc"
STORE = UPD / "persistentstorage" / "store" / "INC"
SQL = UPD / "persistentstorage" / "sql" / "INC"
ECOM = UPOS / "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc"

INC_GEN = HERE / "inc"                # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# Symbian include spelling is case-insensitive; rebuild the epoc32/include
# layout as a case-folded symlink tree (generated, never committed) so both
# <bautils.h> and <BAUTILS.H> resolve, exactly as genuine/aplist does.
CASEFOLD_DIRS = {
    "": [
        EKA / "include",
        CS / "inc", CS / "srvinc", CS / "cautils" / "inc",
        CS / "castorage" / "inc", CS / "casrv" / "casrvmgr" / "inc",
        AARCH / "inc", APPUTILS, STORE, SQL, ECOM,
        IMPORTS / "inc",
    ],
    "ecom": [ECOM, IMPORTS / "inc"],
    "xml": [IMPORTS / "inc" / "xml"],
    "xml/dom": [IMPORTS / "inc" / "xml" / "dom", IMPORTS / "inc" / "xml"],
    "usif": [IMPORTS / "inc" / "usif"],
    "usif/scr": [IMPORTS / "inc" / "usif" / "scr", IMPORTS / "inc" / "usif"],
    "usif/sif": [IMPORTS / "inc" / "usif" / "sif", IMPORTS / "inc" / "usif"],
    "mmf": [IMPORTS / "inc" / "mmf"],
    "mmf/common": [IMPORTS / "inc" / "mmf" / "common", IMPORTS / "inc" / "mmf"],
    "connect": [UPOS / "genericservices" / "activebackupclient" / "inc",
                IMPORTS / "inc"],
}

# classicui's task-list headers for casrvengutils.cpp (AknTaskList.h): include
# the real classicui ones where present, plus uikon coreinc for eikenv.h.
for d in (UPUI / "classicui_plat" / "task_list_api" / "inc",
          UPUI / "commonuisupport" / "uikon" / "coreinc"):
    if d.is_dir():
        CASEFOLD_DIRS[""].append(d)

# Genuine headers the component's own trees do not carry: SaCls.h (system
# agent), sbdefs.h (active backup client), f32file.h (fileserver client API)
# and AknIconUtils.h (uiresources scalable-icons API).
CASEFOLD_DIRS[""].append(UPOS / "genericservices" / "systemagent" / "Inc")
CASEFOLD_DIRS[""].append(UPOS / "genericservices" / "activebackupclient" / "inc")
CASEFOLD_DIRS[""].append(KH / "userlibandfileserver" / "fileserver" / "inc")
CASEFOLD_DIRS[""].append(REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
                         / "uiresources_pub" / "scalable_icons_api" / "inc")
# uikon.hrh (reached through the genuine eikenv.h substitute) lives in the
# UIKON LAF include tree.
CASEFOLD_DIRS[""].append(UPUI / "commonuisupport" / "uilaf" / "inc")
# Genuine homescreensrv platform API headers (caclient_global.h and the rest
# of homescreensrv_plat) sit outside contentstorage/ in the package.
for plat_inc in sorted((UPHS / "homescreensrv_plat").glob("*/inc")):
    CASEFOLD_DIRS[""].append(plat_inc)
# Genuine apmime/system headers casrv.cpp's chain needs (apmstd.h et al).
CASEFOLD_DIRS[""].append(UPOS / "genericservices" / "mimerecognitionfw" / "inc")
# Etext/formatting headers CParaFormat (e32frm.h, frm_para chain) that the
# akn/gul header chain pulls in.
CASEFOLD_DIRS[""].append(REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
                         / "textrendering" / "textformatting" / "inc")
CASEFOLD_DIRS[""].append(REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
                         / "textrendering" / "texthandling" / "inc")
# The genuine OPENFONT.H (TOpenFontSpec etc. for the tagma/etext chain).
CASEFOLD_DIRS[""].append(REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
                         / "fontservices" / "fontstore" / "inc")
# The uikon chunk's own generated include tree (eikenv.h substitute, uiklaf,
# pluginuid spellings), claimed only where no real header above carries it.
CASEFOLD_DIRS[""].append(PORT / "genuine" / "uikon" / "inc")
CASEFOLD_DIRS[""].append(PORT / "genuine" / "uikon" / "imports" / "inc")
# <graphics/gdi/...> and <graphics/windowserver...> spellings reach the
# genuine graphics headers through nested casefold mirrors.
GRAPHICS_INC = [
    PORT / "genuine" / "gdi" / "inc" / "graphics" / "gdi",
    REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics" / "graphicsdeviceinterface"
    / "gdi" / "inc",
    REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics" / "windowing"
    / "windowserver" / "inc",
    # OPENFONT.H / openfontconstants.h (tagma and the etext font chain)
    REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" / "fontservices"
    / "fontstore" / "inc",
]
CASEFOLD_DIRS["graphics/gdi"] = list(GRAPHICS_INC)
CASEFOLD_DIRS["graphics"] = list(GRAPHICS_INC)

# -- modules, one per MMP ----------------------------------------------------
CAMENU_SOURCES = [
    "casrvsession.cpp", "casrv.cpp", "casrvmmchistory.cpp",
    "cainstallnotifier.cpp", "cammcwatcher.cpp", "casrvengutils.cpp",
    "casrvnotifier.cpp", "castorageproxy.cpp", "cabackupnotifier.cpp",
]
CAUTILS_SOURCES = [
    "caentriesarray.cpp", "caentryattribute.cpp", "caidsarray.cpp",
    "cainnerentry.cpp", "cainnericondescription.cpp",
    "cainnernotifierfilter.cpp", "cainnerquery.cpp",
    "calocalizationentry.cpp", "cautils.cpp",
]

MODULES = {
    "camenu": {
        "kind": "dll",
        # camenu.mmp: TARGET camenu.dll, UID 0x1000008D CA_DLL_UID3
        # (contentstorage/inc/cauid.hrh = 0x20022F8D), deffile ../eabi/
        # camenuu.def (the package ships both bwins/ and eabi/).
        "uid2": 0x1000008D, "uid3": 0x20022F8D,
        "def": CS / "eabi" / "camenuu.def",
        "mmp": CS / "group" / "camenu.mmp",
        "srcpath": CS / "srvsrc",
        "sources": CAMENU_SOURCES,
        # cautils has no MMP in this tree (qmake-built helper DLL), and the
        # casrvmanager plugin loader is a separate MMP whose 27-line body the
        # CAMENU image calls through -- both compile in (APMIME precedent),
        # keeping CAMENU inside the loader's 8 provider blocks.
        "extra": [CS / "cautils" / "src" / s for s in CAUTILS_SOURCES] + [
            CS / "casrv" / "casrvmgr" / "src" / "casrvmanager.cpp"],
        "incs": [CS / "srvsrc", CS / "srvinc", CS / "cautils" / "inc"],
    },
    "camenuserver": {
        "kind": "exe",
        # camenusrv.mmp: TARGET camenuserver.exe, UID 0x1000008C CA_SRV_UID3
        # (0x20022F90), EPOCSTACKSIZE 0x5000.  One genuine source; it calls
        # RunCaServer(), camenu.dll export ordinal 1 (eabi/camenuu.def).
        "uid2": 0x1000008C, "uid3": 0x20022F90,
        "def": None,
        "mmp": CS / "group" / "camenusrv.mmp",
        "srcpath": CS / "srvsrc",
        "sources": ["menusrvmain.cpp"],
        "extra": [HERE / "camenuserver_glue.cpp"],
        "incs": [CS / "srvsrc", CS / "srvinc"],
        # RunCaServer() is a PE2 import from CAMENU.DLL ordinal 1; the packer
        # names the provider "camenu.dll" and the R1 loader binds slot 0 from
        # the resident CAMENU.DLL's export directory.
        "imports": [("camenu", [1])],
        "import_syms": {"camenu": {1: "_Z11RunCaServerv"}},
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider images, in import-block resolution order.  Each provider's 1-based
# ordinal comes from its genuine eabi/gcc .def: the loader binds every IAT
# slot from the resident image its import block names (variant/e32load.cpp),
# so the def of the same distribution is the only correct ordinal order.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("estor", UPD / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    ("bafl", UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("apparc", AARCH / "eabi" / "APPARCU.DEF"),
    ("apgrfx", AARCH / "eabi" / "apgrfx_legacyu.def"),
    ("ws32", REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
     / "windowing" / "windowserver" / "eabi" / "WS322U.DEF"),
]

# RTTI/vtable def entries a -fno-rtti build cannot emit as real objects: the
# slot keeps its ordinal and points at the missing-export trap.
NO_SOURCE_TRAP_PREFIXES = ("_ZTI", "_ZTS", "_ZTV")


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


def build_include_tree():
    """Recreate the epoc32/include layout as a case-folded symlink tree.

    Every source dir is walked RECURSIVELY so nested spellings (e.g.
    <graphics/gdi/glyphsample.h>, <ecom/ecom.h>, <usif/scr/scr.h>) resolve at
    their relative subpaths; first dir in the list to carry a name wins.
    """
    # Subdir mirrors (ecom, xml/dom, graphics/...) claim their directory-
    # spelled includes first; the "" root walk fills in everything else.
    for sub, dirs in sorted(CASEFOLD_DIRS.items(), key=lambda kv: kv[0] == ""):
        target_base = INC_GEN / sub if sub else INC_GEN
        target_base.mkdir(parents=True, exist_ok=True)
        for real_first in (False, True):
            for srcdir in dirs:
                if not srcdir.is_dir():
                    continue
                for f in sorted(srcdir.rglob("*"),
                                key=lambda p: (p.name, str(p))):
                    if not f.is_file():
                        continue
                    # pass 1 claims names from real files only; pass 2 fills
                    # the rest from symlinked entries in the other chunks'
                    # generated trees (e.g. uikon/inc/uiklaf/...)
                    if f.is_symlink() != real_first:
                        continue
                    rel = f.relative_to(srcdir)
                    link = target_base / rel
                    if link.exists() or link.is_symlink():
                        continue
                    link.parent.mkdir(parents=True, exist_ok=True)
                    link.symlink_to(f.resolve())
                    for alias in (rel.name.lower(), rel.name.upper(),
                                  f.stem + f.suffix.lower(),
                                  f.stem.lower() + f.suffix):
                        alias_link = link.parent / alias
                        if not alias_link.exists() and not alias_link.is_symlink():
                            alias_link.symlink_to(f.resolve())


# The graphics chunk's substitute headers (fntstore.h, openfont.h) may be
# reached through shared headers; read-only reuse, placed AFTER this chunk's
# own imports/inc so a name this chunk substitutes is never shadowed.
GFX_IMPORTS = PORT / "genuine" / "gdi" / "imports" / "inc"
UIKON_IMPORTS = PORT / "genuine" / "uikon" / "imports" / "inc"


def includes_for(mod):
    incs = list(mod["incs"]) + [INC_GEN, IMPORTS / "inc"] + \
        list(gb.GENUINE_INCLUDES)
    for extra in (GFX_IMPORTS, UIKON_IMPORTS):
        if extra.is_dir():
            incs.append(extra)
    return incs


def compiler_for(src):
    if src.suffix.lower() in (".cpp", ".cc", ".cxx"):
        return "g++"
    return gb.compiler_for(src)


def compile_one(src, obj, incs, defines, extra_flags=()):
    cmd = [compiler_for(src)] + list(gb.COMPILE_FLAGS)
    cmd += list(extra_flags)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def EXPORTS section.

    Same EXPORTS grammar as tools/genuine_build.py (plain, MSVC-decorated and
    alias names), plus the ABSENT keyword the reference build uses to keep an
    ordinal with no export behind it.  A dropped line would shift every later
    ordinal, so an unparseable line is fatal, never ignored.
    """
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
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


ENTRY_STUB = """
/* Generated by genuine/homescreen/build_homescreen.py: DLL entry stub.  The
   genuine camenu.dll is a resident DLL with no E32Dll entry of its own
   (camenu.mmp declares TARGETTYPE dll and no entrypoint); a resident DLL's
   work is done on demand through its exports. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

STUB_HEADER = """/* Generated by genuine/homescreen/build_homescreen.py: link stubs for the
   symbols the genuine {module} sources call but that no genuine object in
   this image defines -- the bodies live in libraries this tree does not
   contain.  One distinct, named symbol each, declared in
   genuine/homescreen/imports/; the list is recorded in
   obj/{module}_stubs.json.  The expected steady-state count is ZERO: the
   hand-written units under imports/ are supposed to cover every absent
   component explicitly, and tools/r1_genuine_homescreen_test.py fails the
   build if this list is not empty. */

"""


def build_module(name, mod, compile_only=False):
    kind = mod["kind"]
    incs = includes_for(mod)
    defines = list(gb.GENUINE_DEFINES)
    sources = [mod["srcpath"] / s for s in mod["sources"]] + \
        list(mod.get("extra", [])) + sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines,
                    extra_flags=["-include",
                                 str(IMPORTS / "homescreen_prefix.h")])
        objs.append(obj)

    if kind != "dll" and (PORT / "user" / "start.S").exists():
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
        declared = False
        for provider, ords in mod.get("imports", []):
            for ordinal, mapped in mod.get("import_syms", {}).get(provider,
                                                                 {}).items():
                if mapped == sym:
                    imports.append((sym, provider, ordinal))
                    declared = True
        if declared:
            continue
        for key, table in providers:
            if key != name and sym in table:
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
            f"[{name}] {len(stubs)} undefined symbol(s) have neither a genuine "
            f"provider def nor a hand-written body in genuine/homescreen/"
            f"imports/: {stubs[:12]}\nAdd an explicit stub unit there (the "
            f"generated-stub fallback is disabled).")

    extra_objs = []
    exports = []
    if kind == "dll":
        exports = def_entries(mod["def"])
        defined = defined_symbols(objs)
        missing = [(o, n, ab) for o, n, ab in exports if n not in defined]
        traps = [(o, n, ab) for o, n, ab in missing
                 if ab or n.startswith(NO_SOURCE_TRAP_PREFIXES)]
        fatal = [(o, n, ab) for o, n, ab in missing
                 if not ab and not n.startswith(NO_SOURCE_TRAP_PREFIXES)]
        if fatal:
            raise SystemExit(f"[{name}] exports with no implementing symbol "
                             f"and no trap policy: {[(o, n) for o, n, _ in fatal][:8]}")

        if traps:
            body = [f"/* Generated by genuine/homescreen/build_homescreen.py: "
                    f"unimplemented genuine export slots. */\n"
                    ".section .text\n"]
            seen = set()
            for ordinal, exp, _ in traps:
                if exp in seen:
                    continue
                seen.add(exp)
                body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                            f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                            f".size {exp}, .-{exp}\n")
            body.append('.section .note.GNU-stack,"",@progbits\n')
            extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
        (OBJ / f"{name}_traps.json").write_text(json.dumps(
            {"module": name, "def": str(mod["def"]),
             "trapped": [{"ordinal": o, "name": n, "absent": ab}
                         for o, n, ab in traps]}, indent=1) + "\n")
        print(f"[{name}] {len(traps)} export slot(s) trapped "
              f"({len(exports) - len(traps)} implement a genuine body)")

    blocks = []
    if kind == "dll":
        extra_objs.append(write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB))
    thunk_body = ["/* Generated by genuine/homescreen/build_homescreen.py: "
                  "PE2 import thunks, one per import slot. */\n"
                  ".section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    extra_objs.append(write_asm(OBJ / f"{name}_thunks.S", "".join(thunk_body)))
    blocks = _dll_blocks(imports)
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    if run("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)).returncode:
        raise SystemExit(f"[{name}] export pad asm failed")
    extra_objs.append(pad_obj)

    script = HERE / "link_homescreen.ld"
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
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script), "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks,
                                     iat_start, uid3=mod["uid3"]))
    uid1 = KDynamicLibraryUidValue if kind == "dll" else KExecutableImageUidValue
    struct.pack_into("<4I", blob, 0, uid1, mod["uid2"], mod["uid3"],
                     uid_checksum(uid1, mod["uid2"], mod["uid3"]))
    flags, = struct.unpack_from("<I", blob, 44)
    if kind == "dll":
        struct.pack_into("<I", blob, 44, flags | KImageDll)
    else:
        struct.pack_into("<I", blob, 44, flags & ~KImageDll)

    if kind == "dll":
        targets = []
        for ordinal, exp, _ in exports:
            if exp not in symbols:
                raise SystemExit(f"[{name}] export {ordinal} {exp!r} has no "
                                 f"ELF symbol (not implemented, not trapped)")
            target = symbols[exp][0] - CODE_BASE
            if not 0 <= target < iat_start:
                raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
            targets.append(target)
        export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
        if export_dir_off + 4 * len(targets) > iat_start:
            raise SystemExit(f"[{name}] export pad overlaps the IAT")
        code_off, = struct.unpack_from("<I", blob, 100)
        exp_off = code_off + export_dir_off
        struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
        struct.pack_into("<II", blob, 88, exp_off, len(targets))
        text_size, = struct.unpack_from("<i", blob, 96)
        struct.pack_into("<i", blob, 96,
                         max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    ext = ".DLL" if kind == "dll" else ".E32"
    out = OUT / f"{name.upper()}{ext}"
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes)")
    return out


def _dll_blocks(imports):
    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    return blocks


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default both)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    modules = args.module or ["camenu", "camenuserver"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    built = []
    for name in modules:
        out = build_module(name, MODULES[name], args.compile_only)
        if out:
            r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
            if r.returncode:
                raise SystemExit(f"[{name}] e32read rejected {out}")
            print(f"[{name}] e32read: OK")
            built.append(out)
    for out in built:
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
