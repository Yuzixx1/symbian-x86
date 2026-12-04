#!/usr/bin/env python3
"""build_wserv.py -- build the GENUINE window server (WSERV.E32) and its
client library (WS32.DLL) as PE2 E32 images.

Sources are the unmodified upstream files named by the real MMPs in
upstream-symbian/oss.FCL.sf.os.graphics/windowing/windowserver (read-only):

  group/wserv_nonnga.mmp  TARGETTYPE exe  SOURCEPATH ../nonnga/SERVER
                          -> WSERV.E32   (42 sources, plus ../SERVER headers)
  group/w32_nonnga.mmp    TARGETTYPE dll  SOURCEPATH ../nonnga/CLIENT
                          deffile WS322.DEF -> WS32.DLL (exports from
                          eabi/WS322U.DEF, the Itanium-mangled GCC list)
  group/ws32lib.mmp       TARGETTYPE implib, same WS322.DEF -> the .lib/implib
  group/ws32_switch.mmp   emulator-only ws32switch.cpp -> not built here

WINS-only switch units (wserv_switch.mmp / ws32_switch.mmp) and the NGA
variants are out of scope: this port is the classic non-NGA screen driver
path, exactly like the EWSRV target.

Conventions (compile flags, define set, include roots, link scripts,
parse_def, CODE_BASE) come from tools/genuine_build.py, the proven
genuine-source pipeline; PE2 packing with N provider imports is
genuine/pack_multi.py (the landed N-DLL loader's packer).

Usage (from qemu-port/):
  python3 genuine/wserv/build_wserv.py                  # both images
  python3 genuine/wserv/build_wserv.py --module wserv
  python3 genuine/wserv/build_wserv.py --compile-only   # compile + report only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/wserv
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
W = UP / "windowing" / "windowserver"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
GDI = UP / "graphicsdeviceinterface" / "gdi"
BITGDI = UP / "graphicsdeviceinterface" / "bitgdi"
FBS = UP / "fbs" / "fontandbitmapserver"
SCREENDRIVER = UP / "graphicsdeviceinterface" / "screendriver"
COMMONGFX = UP / "graphicsutils" / "commongraphicsheaders" / "inc"
SG = UP / "graphicsresourceservices" / "graphicsresourceinterface" / "inc"
SGR = UP / "graphicsresourceservices" / "graphicsresource" / "inc"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (compile flags/defines/link scripts)
import pack_multi                     # noqa: E402  (PE2 packer, N provider imports)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"       # link-only stubs for absent SDK libraries
OUT = PORT / "genuine" / "build"
SRC_VIEW = HERE / "src"          # generated source view (symlinks + patches)
PATCHED = HERE / "patched"       # files that replace their upstream original

# --- casefold include tree -------------------------------------------------
# Genuine sources spell includes as <graphics/wsgraphicdrawerinterface.h>,
# <w32std.h>, "w32comm.h", ... while the upstream tree stores mixed-case names
# in per-directory inc/ trees.  The epoc32/include layout is reconstructed as a
# symlink tree (generated, never committed) so both spellings resolve.
CASEFOLD_DIRS = {
    "": [W / "inc", W / "inc" / "openwfc", W / "inc" / "Graphics" / "openwfc",
         # SERVER/openwfc holds panics.h, the window-server panic enum plus the
         # WS_ASSERT_DEBUG/WS_PANIC_DEBUG macros the classic server compiles with.
         W / "SERVER" / "openwfc",
         W / "nonnga" / "SERVER", W / "SERVER",
         W / "nonnga" / "CLIENT", W / "stdgraphic",
         GDI / "inc", BITGDI / "inc", FBS / "inc", FBS / "sfbs",
         SCREENDRIVER / "inc", COMMONGFX,
         EKA / "include", KH / "halservices" / "hal" / "inc",
         KH / "userlibandfileserver" / "fileserver" / "inc"],
    "graphics": [W / "inc" / "Graphics", W / "inc" / "graphics",
                 W / "inc" / "Graphics" / "openwfc", W / "inc" / "openwfc",
                 GDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
                 COMMONGFX, SGR, SG],
    "sgresource": [SGR, SG],
    "graphics/gdi": [GDI / "inc"],
    "graphics/openwfc": [W / "inc" / "Graphics" / "openwfc"],
    # The server headers spell some includes with the upstream directory case
    # (<Graphics/WSGRAPHICDRAWERINTERFACE.H>), which is not a case-fold issue but
    # a literal subdirectory: keep their exact filenames here too.
    "Graphics": [W / "inc" / "Graphics", W / "inc" / "Graphics" / "openwfc",
                 W / "inc" / "openwfc", FBS / "inc", GDI / "inc", COMMONGFX],
    "Graphics/openwfc": [W / "inc" / "Graphics" / "openwfc", W / "inc" / "openwfc"],
    "bitgdi": [BITGDI / "inc"],
    "openwfc": [W / "inc" / "openwfc", W / "inc" / "Graphics" / "openwfc"],
    "wserv": [W / "inc"],
}

# --- per-module build descriptions (from the MMPs) -------------------------
MODULES = {
    "wserv": {
        "out": "WSERV.E32", "type": "exe",
        "uid2": 0x1000008C, "uid3": 0x10003B20,     # MMP UID 268435596 268450592
        "def": None,                                # an EXE exports nothing
        "srcpath": W / "nonnga" / "SERVER",
        "sources": [
            "ANIMDLL.CPP", "BITMAP.CPP", "backedupwindow.cpp", "CAPKEY.CPP",
            "CLIENT.CPP", "cliwin.cpp", "debugbar.cpp", "Direct.CPP",
            "EVENT.CPP", "EVQUEUE.CPP", "gc.cpp", "GRAPHICDRAWER.CPP",
            "GROUPWIN.CPP", "INIFILE.CPP", "KEYBEMUL.CPP", "KEYCLICK.CPP",
            "OBJECT.CPP", "offscreenbitmap.cpp", "PASSWORD.CPP",
            "playbackgc.cpp", "POINTER.CPP", "PRIKEY.CPP",
            "redrawmsgwindow.cpp", "REDRAWQ.CPP", "ROOTWIN.CPP", "scrdev.cpp",
            "screen.cpp", "ScreenRedraw.cpp", "SERVER.CPP", "SPRITE.CPP",
            "TCURSOR.CPP", "UTILS.CPP", "walkwindowtree.cpp", "WINBASE.CPP",
            "WINDOW.CPP", "wnredraw.cpp", "WSANIMGC.CPP", "wsfont.cpp",
            "WsMemMgr.cpp", "WSOBJIX.CPP", "wspluginmanager.cpp",
            "WSTOP.CPP", "wstypes.cpp",
        ],
        "incs": [W / "nonnga" / "SERVER", W / "SERVER", W / "inc"],
        # wserv_nonnga.mmp links ektran.lib (capture keys + key translation).
        # That library IS in this tree: kernelhwsrv/kernel/eka/ewsrv/ ships the
        # genuine EKTRAN sources, and genuine EWSRV already compiles them, so
        # they are compiled in here instead of stubbed.  ky_tran.cpp is the
        # port copy (patched/ky_tran.cpp, the same file genuine EWSRV
        # compiles): its built-in minimal keymap lets CKeyTranslator::New()
        # survive without EKDATA.DLL and without the !Loader session
        # (docs/KEYMAP_FIX_STATUS.md); the upstream copy leaves -4 there and
        # WSERV dies in WSTOP step 16.
        "extra": [EKA / "ewsrv" / "ky_capt.cpp", HERE / "patched" / "ky_tran.cpp"],
        # wspluginmanager.cpp uses REComSession/TEComResolverParams without
        # including <ecom.h> (the SDK's own header chain supplied it); ECOM has
        # no source or .def in this tree, so the substitute header is
        # force-included rather than the upstream file being edited.
        "extra_flags": ["-include", "ecom.h"],
        # wserv_nonnga.mmp: EPOCSTACKSIZE 0x4000, EPOCHEAPSIZE 0x00010000
        # 0x00300000.  The first allocating statement the server reaches is
        # CIniFile::NewL (WSTOP.CPP:380), which allocates a TFindFile search
        # path, the CDir/TEntry machinery and the INI sections.
        "stack": 0x4000, "heap_min": 0x10000, "heap_max": 0x300000,
    },
    "ws32": {
        "out": "WS32.DLL", "type": "dll",
        "uid2": 0x1000008D, "uid3": 0x10003B21,     # MMP UID 268435597 268450593
        "def": W / "eabi" / "WS322U.DEF",
        "srcpath": W / "nonnga" / "CLIENT",
        "sources": [
            "MWSCLI.CPP", "RANIM.CPP", "RBITMAP.CPP", "RBUFFER.CPP",
            "RCLICK.CPP", "RDirect.CPP", "RGC.CPP", "RSCRDEV.CPP",
            "RSPRITE.CPP", "RWINDOW.CPP", "RWS.CPP", "w32comm.cpp",
            "WSGRAPHIC.CPP", "advancedpointerevent.cpp", "scrdevextension.cpp",
        ],
        "incs": [W / "nonnga" / "CLIENT", W / "inc"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  Each provider's 1-based ordinal comes
# from its genuine eabi/gcc .def; the loader binds every IAT slot from the
# resident DLL its import block names, so the PE2 image carries one block per
# provider (genuine/pack_multi.py --imports).
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("hal", KH / "halservices" / "hal" / "eabi" / "halu.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("wsgraphicdrawer", W / "eabi" / "GRAPHICDRAWERU.DEF"),
    # ECOM client: the genuine plugin framework (genuine/ecom/build_ecom.py
    # -> genuine/build/ECOM.DLL).  WSERV's plugin manager
    # (wspluginmanager.cpp) resolves every graphics plugin -- including the
    # render-stage factories CScreenRedraw::ConstructL needs -- through
    # REComSession::CreateImplementationL.  Linking the genuine client means
    # the server genuinely asks !ecomserver, instead of the old
    # imports/ecom_shims.cpp "framework absent" stub whose NULL returns left
    # CScreenRedraw::iRenderStages NULL and killed WSERV with a wild vcall
    # on the first scheduled redraw (measured: WSERV+0x191d2,
    # CScreenRedraw::OnAnimation, this==NULL).
    ("ecom", REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
     "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" / "EComu.def"),
]

# Genuine export slots with no implementing source anywhere: the `_ZTI*`
# typeinfo objects in WS322U.DEF (the ARM/EABI build emitted them; these images
# are -fno-rtti, and EUSER exports no typeinfo for CBase/CActive either).  The
# ordinals are kept -- dropping one would shift every later export -- and the
# slot points at an explicit trap that panics with its ordinal.
NO_SOURCE_TRAP_PREFIXES = ("_ZTI", "_ZTS")

# WS322U.DEF also exports APIs that the *shipped* OSS sources do not implement
# at all (they were added to the binary interface after this source drop):
# RWindowBase's background-overlay API, RWsSession's overlay/effect API and
# CWindowGc::DrawResource.  Their ordinals are kept for the same reason and
# their slots are trapped; tools/r1_genuine_wserv_test.py reports them by name.
NO_SOURCE_EXPORTS = frozenset((
    "_ZN11RWindowBase20SetBackgroundOverlayE4TRgb",
    "_ZN11RWindowBase18NotifyOnSizeChangeER14TRequestStatus",
    "_ZN11RWindowBase22NotifyOnPositionChangeER14TRequestStatus",
    "_ZN11RWindowBase24NotifyOnSizeChangeCancelEv",
    "_ZN11RWindowBase28NotifyOnPositionChangeCancelEv",
    "_ZN10RWsSession33PreferredOverlayConfigurationSizeEv",
    "_ZN11RWindowBase20GetBackgroundOverlayER21TOverlayConfiguration",
    "_ZN11RWindowBase20SetBackgroundOverlayERK21TOverlayConfigurationi",
    "_ZN11RWindowBase23RemoveBackgroundOverlayEi",
    "_ZN9CWindowGc12DrawResourceERK6TPointRK17RWsDrawableSourceNS_17TGraphicsRotationE",
    "_ZN9CWindowGc12DrawResourceERK5TRectRK17RWsDrawableSourceNS_17TGraphicsRotationE",
    "_ZN9CWindowGc12DrawResourceERK5TRectRK17RWsDrawableSourceS2_NS_17TGraphicsRotationE",
    "_ZN9CWindowGc12DrawResourceERK5TRectRK17RWsDrawableSourceRK6TDesC8",
    # These three declare their flag word as a different type than the shipped
    # W32STD.H does (the .def mangles `...10TBitFlagsTImE`, the header says
    # TBitFlags), so no source here can produce those exact symbols.
    "_ZN10RWsSession14RegisterEffectEiiRK4TBufILi256EES3_S3_j10TBitFlagsTImE",
    "_ZN10RWsSession15OverrideEffectsEiiRK4TBufILi256EES3_S3_10TBitFlagsTImE",
    "_ZN11RWindowBase15OverrideEffectsEiRK4TBufILi256EES3_S3_10TBitFlagsTImE",
))


def trappable(symbol):
    return symbol.startswith(NO_SOURCE_TRAP_PREFIXES) or \
        symbol in NO_SOURCE_EXPORTS


def run(*args, **kw):
    # The harness exports an LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++; inheriting it breaks the host cc1plus. Strip it for children.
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
                # lowercase, case-preserved-stem, and exact name: Symbian
                # include spelling is case-insensitive on the reference
                # platforms, and a few server headers use the upstream case
                # verbatim (Graphics/WSGRAPHICDRAWERINTERFACE.H).
                for alias in (f.name.lower(), f.stem + f.suffix.lower(), f.name):
                    link = d / alias
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())
    graphics = INC_GEN / "graphics"
    graphics.mkdir(parents=True, exist_ok=True)
    for f in (IMPORTS / "inc").glob("*.h"):
        link = graphics / f.name.lower()
        if not link.exists() and not link.is_symlink():
            link.symlink_to(f.resolve())


def includes_for(mod):
    return [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
        [IMPORTS / "inc"]


def compiler_for(src):
    # Symbian sources use uppercase extensions (.CPP), the port runtime is a
    # lowercase .c, and genuine_build.compiler_for only accepts the lowercase
    # C++ spelling.
    suffix = Path(src).suffix
    if suffix.lower() in (".cpp", ".cc", ".cxx") or suffix == ".C":
        return "g++"
    if suffix.lower() == ".c":
        return "gcc"
    if suffix in (".S", ".s", ".asm"):
        return "gcc"
    raise ValueError(f"unknown source extension: {src}")


def compile_command(src, obj, incs, defines, extra=(), flags=None):
    """The exact compile argv for src->obj (the object-cache key half)."""
    cc = compiler_for(src)
    # -include/asm-level extras only make sense for C++: force-including a C++
    # header into C (user/runtime.c) or into asm (user/start.S) does not parse.
    if cc != "g++":
        extra = ()
    cmd = [cc] + (list(flags) if flags else list(gb.COMPILE_FLAGS)) + list(extra)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    return cmd


def compile_one(src, obj, incs, defines, extra=(), flags=None):
    """Compile src->obj through the shared dependency-keyed cache.

    The shared helper (gb.object_is_stale/gb.compile_cached) keys the cache
    on the compile command plus the CONTENT of the include closure the
    compiler itself reports (-MD), so a changed header -- the s32strm.h ABI
    fix -- rebuilds every object that includes it.  Source mtime alone was
    the PHASE-30 defect: the header fix could not ride along.
    """
    cmd = compile_command(src, obj, incs, defines, extra, flags)
    r = gb.compile_cached(obj, cmd, run)
    if r.returncode:
        raise SystemExit(f"compile failed: {src}")


def defined_symbols(objs):
    r = run("nm", "--defined-only", *objs)
    out = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if parts:
            out.add(parts[-1])
    return out


def undefined_in(objs):
    r = run("nm", "-u", *objs)
    out = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if parts:
            out.add(parts[-1])
    return out


def _sections(elf):
    blob = elf.read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40) for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    return blob, sections, names


def text_end(elf):
    """End offset (from CODE_BASE) of .text in a linked ELF."""
    _, sections, names = _sections(elf)
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def elf_symbols(blob):
    """{name: (value, shndx)} from an ELF32-i386 symbol table."""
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


def provider_tables():
    out = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            out.append((key, {}))
            continue
        out.append((key, {name: ordinal for ordinal, name in gb.parse_def(deff)}))
    return out


def compile_flags(mod):
    """genuine_build.py's flag set, with -frtti for the DLL that exports _ZTI*."""
    flags = list(gb.COMPILE_FLAGS)
    if mod.get("rtti"):
        flags = [f for f in flags if f != "-fno-rtti"] + ["-frtti"]
    return flags


def source_view(upstream_dir):
    """Symlink view of an upstream source directory, with patched files on top.

    qemu-port never writes to upstream-symbian/ (read-only source to compile
    FROM), but some genuine files need a port-owned copy: patched/WSTOP.CPP and
    patched/INIFILE.CPP carry the startup RDebug markers that name the call
    WSERV.E32's EWsPanicFailedToInitialise hides (see patched/WSTOP.CPP).
    Compiling through a symlink view lets a copy under patched/ shadow the
    original *including for quoted includes*, because gcc resolves "..." relative
    to the path it opened.  Same mechanism as genuine/fbs/build_fbs.py.

    Copies are rewritten only when their contents change, so an unchanged patch
    does not invalidate every object in the module.
    """
    view = SRC_VIEW / upstream_dir.name
    view.mkdir(parents=True, exist_ok=True)
    for f in sorted(upstream_dir.iterdir()):
        if not f.is_file():
            continue
        link = view / f.name
        if not link.is_symlink() and not link.exists():
            link.symlink_to(f.resolve())
    for f in sorted(PATCHED.iterdir()):
        if not f.is_file():
            continue
        link = view / f.name
        if link.is_symlink():
            link.unlink()
            link.write_bytes(f.read_bytes())
        elif not link.exists() or link.read_bytes() != f.read_bytes():
            link.write_bytes(f.read_bytes())
    return view


def build_module(name, mod, compile_only=False):
    incs = includes_for(mod)
    defines = list(gb.GENUINE_DEFINES)
    flags = compile_flags(mod)
    view = source_view(mod["srcpath"])
    sources = [view / s for s in mod["sources"]] + \
        list(mod.get("extra", [])) + sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"missing source: {src}")
    objs = []
    # Object files are only reused when the flag set is unchanged: switching
    # -frtti/-fno-rtti or an include root must not leave stale objects behind
    # (a mixed set produces missing RTTI symbols or mismatched layouts).
    stamp = OBJ / f"{name}_flags.txt"
    stamp_text = " ".join(flags) + "|" + " ".join(defines) + "|" + \
        " ".join(str(i) for i in incs) + "|" + " ".join(mod.get("extra_flags", ()))
    if not stamp.exists() or stamp.read_text() != stamp_text:
        for old in OBJ.glob(f"{name}_*.o"):
            old.unlink()
    stamp.write_text(stamp_text)
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        cmd = compile_command(src, obj, incs, defines,
                              mod.get("extra_flags", ()), flags)
        if gb.object_is_stale(obj, cmd):
            print(f"[{name}] compile {src.name}", flush=True)
            compile_one(src, obj, incs, defines, mod.get("extra_flags", ()), flags)
        objs.append(obj)

    undef = undefined_in(objs) - defined_symbols(objs)
    providers = provider_tables()
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym in ("__divdi3", "__udivdi3", "__moddi3", "__umoddi3"):
            continue                        # libgcc
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (order[i[1]], i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"other={len(unknown)}")
    for s in unknown[:60]:
        print(f"    UNBOUND {s}")
    if len(unknown) > 60:
        print(f"    ... {len(unknown) - 60} more")
    if compile_only:
        return None

    # ---- link -----------------------------------------------------------
    script = HERE / "link_wserv.ld" if mod["type"] != "dll" else gb.LINK_SCRIPTS["dll"]
    extra_objs = []
    if mod["type"] != "dll":
        # The port process entry (user/start.S -> app_main) plus the glue that
        # calls the genuine E32Main; user/runtime.c is the same freestanding
        # runtime EWSRV links.
        for src in (PORT / "user" / "start.S", PORT / "user" / "runtime.c",
                    HERE / "wserv_glue.cpp"):
            obj = OBJ / f"{name}_port_{src.stem}.o"
            cmd = compile_command(src, obj, incs, defines,
                                  mod.get("extra_flags", ()))
            if gb.object_is_stale(obj, cmd):
                compile_one(src, obj, incs, defines, mod.get("extra_flags", ()))
            extra_objs.append(obj)
    else:
        # A DLL needs an entry symbol inside .text for the E32 header.
        entry = OBJ / f"{name}_entry.S"
        entry.write_text('.section .text.start,"ax"\n.globl _start\n_start:\n'
                         '    ret\n.section .note.GNU-stack,"",@progbits\n')
        entry_obj = OBJ / f"{name}_entry.o"
        run("gcc", "-m32", "-c", str(entry), "-o", str(entry_obj))
        extra_objs.append(entry_obj)

    # ---- exports (DLL only) ---------------------------------------------
    exports = gb.parse_def(mod["def"]) if mod["def"] else []
    if exports:
        # Export slots that no source implements (the .def's `_ZTI*` typeinfo
        # objects) keep their ordinal and point at a named trap.
        implemented = defined_symbols(objs + extra_objs)
        trapped = [(o, n) for o, n in exports
                   if n not in implemented and trappable(n)]
        fatal = [(o, n) for o, n in exports
                 if n not in implemented and not trappable(n)]
        if fatal:
            for ordinal, exp in fatal:
                print(f"    MISSING {ordinal} {exp}")
            raise SystemExit(f"[{name}] exports with no implementing source: {fatal[:6]}")
        if trapped:
            trap_src = OBJ / f"{name}_traps.S"
            trap_body = ["/* Generated by build_wserv.py: unimplemented export "
                         "slots. */\n.section .text\n"]
            for ordinal, exp in trapped:
                trap_body.append(
                    f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                    f"    push ${ordinal}\n    jmp WservMissingExportTrap\n"
                    f".size {exp}, .-{exp}\n")
            trap_body.append('.section .note.GNU-stack,"",@progbits\n')
            trap_src.write_text("".join(trap_body))
            trap_obj = OBJ / f"{name}_traps.o"
            if run("gcc", "-m32", "-c", str(trap_src), "-o", str(trap_obj)).returncode:
                raise SystemExit(f"[{name}] trap asm failed")
            extra_objs.append(trap_obj)
            (OBJ / f"{name}_traps.json").write_text(json.dumps(
                {"module": name,
                 "trapped": [{"ordinal": o, "name": n} for o, n in trapped]},
                indent=1) + "\n")
            print(f"[{name}] {len(trapped)} export slots trapped (no source in "
                  f"tree): " + ", ".join(n for _, n in trapped[:3])
                  + (" ..." if len(trapped) > 3 else ""))
        else:
            (OBJ / f"{name}_traps.json").write_text(
                json.dumps({"module": name, "trapped": []}, indent=1) + "\n")

        pad = OBJ / f"{name}_export_pad.s"
        pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                       ".global _genuine_export_base\n_genuine_export_base:\n"
                       f".space {4 * len(exports)}\n")
        pad_obj = OBJ / f"{name}_export_pad.o"
        compile_one(pad, pad_obj, incs, defines)
        extra_objs.append(pad_obj)

    def libgcc():
        env = dict(os.environ)
        env.pop("LD_LIBRARY_PATH", None)
        return subprocess.check_output(
            ["gcc", "-m32", "-print-libgcc-file-name"], text=True, env=env).strip()

    # one thunk per IAT slot: genuine code calls the symbol, the thunk jumps
    # through the PE2 slot the loader overwrites with its provider's export.
    thunks = OBJ / f"{name}_thunks.S"
    body = ["/* Generated by build_wserv.py: PE2 import thunks. */\n.section .text\n"]
    for sym, _, _ in imports:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    thunks.write_text("".join(body))
    thunk_obj = OBJ / f"{name}_thunks.o"
    if run("gcc", "-m32", "-c", str(thunks), "-o", str(thunk_obj)).returncode:
        raise SystemExit(f"[{name}] thunk asm failed")

    # pass 1: measure .text.  The thunks are already included (their count is
    # known, only the slot addresses are not), so the measured .text really is
    # the final one and the IAT cannot land inside code.
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)]
    ld1 += [str(o) for o in objs + extra_objs + [thunk_obj]] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)

    # one thunk per IAT slot: genuine code calls the symbol, the thunk jumps
    # through the PE2 slot the loader overwrites with its provider's export.
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script), "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in objs + extra_objs + [thunk_obj]] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    blocks = []
    for _, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    summary = ", ".join(f"{key}:{len(ords)}" for key, ords in blocks)
    print(f"[{name}] import blocks ({len(blocks)} providers, "
          f"{len(imports)} slots): {summary}")
    # The PE2 import section carries one block per provider and one IAT slot per
    # imported function; the landing loader's build-side limits live in
    # tools/elf2e32.py (K_MAX_IMPORT_DLLS/K_MAX_IMPORT_SLOTS) and mirror
    # variant/qemu_variant.h (KE32MaxImportDlls/KE32MaxImportSlots).  Report the
    # exact overflow instead of letting the packer raise a bare ValueError.
    from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS
    if len(blocks) > K_MAX_IMPORT_DLLS or len(imports) > K_MAX_IMPORT_SLOTS:
        raise SystemExit(
            f"[{name}] BLOCKED by the PE2 import limits of the landed N-DLL "
            f"loader: this image needs {len(blocks)} provider DLLs and "
            f"{len(imports)} IAT slots, the loader allows "
            f"{K_MAX_IMPORT_DLLS} and {K_MAX_IMPORT_SLOTS}.  Raise "
            f"KE32MaxImportDlls/KE32MaxImportSlots in variant/qemu_variant.h and "
            f"K_MAX_IMPORT_DLLS/K_MAX_IMPORT_SLOTS in tools/elf2e32.py "
            f"(files owned by the loader chunk), then re-run.  Per-provider: "
            f"{summary}")

    image = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                      uid3=mod["uid3"]))
    blob = image
    # EPOCHEAPSIZE/EPOCSTACKSIZE from the module's own genuine MMP: pack_multi
    # stamps the generic 4K/1M/8K triple (header +48..+68), which for WSERV
    # leaves ~3 KiB usable after hybrid-heap bookkeeping - less than one
    # CIniFile/TFindFile allocation.  Same stamping genuine/fbs/build_fbs.py
    # does for FBSERV (its MMP's 16K/4M).
    struct.pack_into("<3i", blob, 56, mod.get("heap_min", 4096),
                     mod.get("heap_max", 1048576), mod.get("stack", 8192))
    if mod["type"] == "dll":
        symbols = elf_symbols(elf.read_bytes())
        targets = []
        for ordinal, exp in exports:
            if exp not in symbols:
                raise SystemExit(f"[{name}] export {ordinal} {exp!r} has no "
                                 f"implementing symbol in {elf}")
            target = symbols[exp][0] - CODE_BASE
            if not 0 <= target < iat_start:
                raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
            targets.append(target)
        export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
        if export_dir_off + 4 * len(targets) > iat_start:
            raise SystemExit(f"[{name}] export pad overlaps the IAT")
        struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, mod["uid2"],
                         mod["uid3"],
                         uid_checksum(KDynamicLibraryUidValue, mod["uid2"], mod["uid3"]))
        flags, = struct.unpack_from("<I", blob, 44)
        struct.pack_into("<I", blob, 44, flags | KImageDll)
        code_off, = struct.unpack_from("<I", blob, 100)
        exp_off = code_off + export_dir_off
        struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
        struct.pack_into("<II", blob, 88, exp_off, len(targets))
        text_size, = struct.unpack_from("<i", blob, 96)
        struct.pack_into("<i", blob, 96, max(text_size, export_dir_off + 4 * len(targets)))
        struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
        struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))
    else:
        # The heap/stack stamping above rewrote header bytes after the packer
        # computed the image CRC, so recompute it as the DLL path does.
        code_off, = struct.unpack_from("<I", blob, 100)
        struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
        struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / mod["out"]
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes, {len(imports)} imports from "
          f"{len(blocks)} provider(s), IAT {iat_start:#x}, "
          f"{len(exports)} exports)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default both)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report unresolved symbols only")
    args = ap.parse_args()

    modules = args.module or ["wserv", "ws32"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for name in modules:
        build_module(name, MODULES[name], args.compile_only)


if __name__ == "__main__":
    main()
