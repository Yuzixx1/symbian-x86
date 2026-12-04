#!/usr/bin/env python3
"""build_hsapplication.py -- build the GENUINE S60 homescreen desktop app
(the one genuine HSAPPLAUNCHER.E32 launches by name) as a PE2 E32 EXE.

From the unmodified upstream qmake sources (read-only):

  upstream-symbian/oss.FCL.sf.app.homescreen/homescreenapp/hsapplication/
      hsapplication.pro      TEMPLATE app, CONFIG += console
                             TARGET.UID3 = 0x20022F35   -> HSAPPLICATION.E32
                             LIBS hsutils hsdomainmodel caclient
                                  apgrfx cone efsrv
                                  xqservice xqserviceutil XQKeyCapture
      hsapplication.pri      SOURCES src/main.cpp, hshomescreen.cpp,
                             hsstatemachine.cpp + (symbian)
                             hshomescreenclientserviceprovider.cpp,
                             hsrecoverymanager.cpp
                             HEADERS inc/*.h

There is no MMP: hsapplication is qmake-built, so the genuine .pro/.pri
SOURCES list above is the source set (the same rule the homescreen chunk
applied to cautious qmake sources; TARGET itself is qmake's directory name).

Dependency handling, exactly as the .pro names it:

  euser, efsrv             PE2 imports bound positionally against the
                           genuine .def files (EKA bx86gcc/euseru.def,
                           kernelhwsrv fileserver bx86/efsrvu.def);
                           RDebug::Printf, RProperty::Get/Set (EUSER),
                           RFs::Connect/CreatePrivatePath/Close (EFSRV).
  eikcore                  PE2 imports against the genuine
                           classicui/commonuisupport/uikon/eabi/EIKCOREU.DEF
                           (CEikonEnv::Static/WsSession/RootWin used by
                           setHomescreenAsSystemAppL in main.cpp); the
                           resident provider image is genuine/build/EIKCORE.DLL.
  apgrfx                   PE2 imports against the genuine
                           appfw/apparchitecture/eabi/apgrfxu.def
                           (CApaWindowGroupName in setHomescreenAsSystemAppL);
                           the resident provider image is genuine/build/APGRFX.DLL.
  hsdomainmodel            PE2 imports against the genuine
                           homescreenapp/hsdomainmodel/eabi/hsdomainmodelu.def
                           (HsDatabase/HsConfiguration/HsScene/HsPage/
                           HsWallpaper/HsContentService/HsSystemEvents/
                           HsShortcutService/HsWidgetComponentRegistry/
                           HsDbUpdateThread/HsWidgetPositioningOnWidgetAdd).
                           NOTE: no HSDOMAINMODEL.DLL provider image is built
                           in genuine/build/ yet -- the DLL body is the
                           genuine hsdomainmodel qmake library, which is not
                           in this chunk's scope.  Genuine headers from its
                           inc/ are included; the calls bind to its genuine
                           def ordinals.
  hsutils                  PE2 imports against the genuine
                           homescreenapp/hsutils/eabi/hsutilsu.def
                           (HsMenuEventFactory, HsMenuEventTransition,
                           HsSpinnerDialog, HsSnapToLines,
                           HsAdvancedWidgetPositioningOnOrientationChange,
                           HsWidgetOrganizer).  Same provider-image caveat
                           as hsdomainmodel.
  caclient                 PE2 imports against the genuine
                           homescreensrv/contentstorage/caclient/eabi/
                           caclientu.def.  Same provider-image caveat.
  xqservice/xqserviceutil  GENUINELY ABSENT from the workspace (no sources,
  XQKeyCapture             no headers, no eabi .def -- verified by find):
                           the XQService surface the sources name
                           (XQServiceProvider, XQKeyCapture) is declared in
                           imports/inc/xqserviceprovider.h and
                           imports/inc/XQKeyCapture with fail-closed bodies,
                           never imported.
  Qt / Hb / QtMobility     GENUINELY ABSENT as runtimes (the oss.FCL.sf.mw.qt
                           clone ships sources but no built runtime or def
                           surface usable here): the full Qt/Hb/Mobility
                           surface the genuine sources and the genuine
                           hsdomainmodel/hsutils headers name is declared by
                           imports/inc/ substitutes and bodied fail-closed in
                           imports/qt_stubs.cpp / hs_stubs.cpp.
                           moc-generated signal bodies for image-local
                           classes (HsHomeScreen::exit, HsStateMachine::
                           event_exit/event_toIdle/event_toAppLib, ...
                           ::requestFinished) are supplied empty in
                           imports/hs_stubs.cpp.

Import stubs live ONLY in genuine/hsapplication/imports/.  Any undefined
symbol with neither a genuine provider .def entry nor a hand-written body in
imports/ is fatal (the generated-stub fallback is disabled), and the count is
recorded in obj/hsapplication_stubs.json.

Usage (from qemu-port/):
  python3 genuine/hsapplication/build_hsapplication.py
  python3 genuine/hsapplication/build_hsapplication.py --compile-only
  python3 tools/r1_genuine_hsapplication_test.py            # build + verify
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/hsapplication
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
UP = REPO / "upstream-symbian"
UPAPP = UP / "oss.FCL.sf.app.homescreen"
UPHS = UP / "oss.FCL.sf.mw.homescreensrv"
UPOS = UP / "oss.FCL.sf.os.ossrv"
UPUI = UP / "oss.FCL.sf.mw.classicui"
UPAA = UP / "oss.FCL.sf.mw.appsupport" / "appfw" / "apparchitecture"

COMP = UPAPP / "homescreenapp" / "hsapplication"
HSA = UPAPP / "homescreenapp"
DOMAIN = HSA / "hsdomainmodel"
UTILS = HSA / "hsutils"
PSKEYS = UPHS / "homescreensrv_plat" / "homescreen_information_api" / "inc"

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

# hsapplication.pro symbian LIBS that have a genuine eabi .def in this
# workspace.  xqservice/xqserviceutil/XQKeyCapture are deliberately absent:
# genuinely absent from the workspace, stubbed in imports/ -- see docstring.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("eikcore", UPUI / "commonuisupport" / "uikon" / "eabi" / "EIKCOREU.DEF"),
    ("apgrfx", UPAA / "eabi" / "apgrfxu.def"),
    ("cone", UPUI / "lafagnosticuifoundation" / "cone" / "eabi" / "CONEU.DEF"),
    ("hsdomainmodel", DOMAIN / "eabi" / "hsdomainmodelu.def"),
    ("hsutils", UTILS / "eabi" / "hsutilsu.def"),
    ("caclient", UPHS / "contentstorage" / "caclient" / "eabi" / "caclientu.def"),
]

MODULE = {
    "name": "hsapplication",
    "kind": "exe",
    # hsapplication.pro: TEMPLATE app, TARGET.UID3 = 0x20022F35.  UID2 is the
    # qmake EPOCEXE convention 0x100039CE (KUidAppExecutableUidValue; that
    # header is not in this workspace, so the value is spelled out).
    "uid2": 0x100039CE,
    "uid3": 0x20022F35,
    "srcpath": COMP / "src",
    "sources": [
        "main.cpp", "hshomescreen.cpp", "hsstatemachine.cpp",
        "hshomescreenclientserviceprovider.cpp", "hsrecoverymanager.cpp",
    ],
    "extra": [HERE / "hsapplication_glue.cpp"],
    "incs": [
        COMP / "inc", COMP,                       # component + .pro INCLUDEPATH
        HSA / "inc",                              # hstest_global.h, hsapp_defs.h
        HSA / "hsutils" / "inc",                  # .pro: ../hsutils/inc
        HSA / "hsdomainmodel" / "inc",            # .pro: ../hsdomainmodel/inc
        PSKEYS,                                   # homescreendomainpskeys.h
    ],
}

# Symbian include trees for the genuine chain main.cpp pulls (f32file.h,
# eikenv.h -> coemain.h -> w32std.h/gdi, apgwgnam.h, uikon.hrh); same roots
# the homescreen chunk proved compile the EIKON/CONE/APGRFX header chain.
SYMBIAN_INCS = [
    # apparchitecture first: its GENUINE apgwgnam.h must win over the uikon
    # chunk's substitute, whose NewLC(RWsSession&) signature (non-const ref)
    # does not match the genuine apgrfxu.def ordinal surface.
    UPAA / "inc",                                           # apgwgnam.h
    KH / "userlibandfileserver" / "fileserver" / "inc",     # f32file.h
    # The uikon chunk's proven substitute/generated trees first: they carry
    # the bafl/store/apg substitute surfaces and the uiklaf nested spellings
    # that the genuine EIKON/CONE header chain needs (read-only consumption,
    # the same rule the homescreen chunk used for genuine/uikon/inc).
    PORT / "genuine" / "uikon" / "inc",
    PORT / "genuine" / "uikon" / "imports" / "inc",
    UPUI / "commonuisupport" / "uikon" / "coreinc",         # eikenv.h
    UPUI / "lafagnosticuifoundation" / "cone" / "inc",      # coemain.h chain
    UPUI / "commonuisupport" / "uilaf" / "inc",             # uikon.hrh
    UP / "oss.FCL.sf.os.graphics" / "windowing" / "windowserver" / "inc",
    UP / "oss.FCL.sf.os.graphics" / "graphicsdeviceinterface" / "gdi" / "inc",
    UP / "oss.FCL.sf.os.textandloc" / "textrendering" / "textformatting" / "inc",
    UP / "oss.FCL.sf.os.textandloc" / "textrendering" / "texthandling" / "inc",
    UP / "oss.FCL.sf.os.textandloc" / "fontservices" / "fontstore" / "inc",
    # <graphics/...> nested spellings: the gdi chunk's generated tree carries
    # them (read-only consumption, same rule as genuine/uikon/inc).
    PORT / "genuine" / "gdi" / "inc",
    PORT / "genuine" / "gdi" / "inc" / "graphics" / "gdi",
    PORT / "genuine" / "gdi" / "inc" / "graphics",
    # apmstd.h (TDataType, apaflrec.h chain) and the bafl chain eikenv.h pulls.
    UP / "oss.FCL.sf.os.ossrv" / "genericservices" / "mimerecognitionfw" / "inc",
    UP / "oss.FCL.sf.os.ossrv" / "lowlevellibsandfws" / "apputils" / "inc",
    UP / "oss.FCL.sf.os.persistentdata" / "persistentstorage" / "store" / "INC",
    # genuine homescreensrv platform APIs (cadefs.h for hswidgetcomponentregistry.h)
    UPHS / "homescreensrv_plat" / "contentstorage_api" / "inc",
]

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# String identities the genuine body defines (main.cpp / hsstatemachine.cpp /
# hsrecoverymanager.cpp): the private-dir database paths and the PS key path.
KHS_DB_PATH_UTF16 = (
    b"c\x00:\x00/\x00p\x00r\x00i\x00v\x00a\x00t\x00e\x00/\x002\x000\x000\x002\x002"
    b"f\x003\x005\x00/\x00h\x00o\x00m\x00e\x00s\x00c\x00r\x00e\x00e\x00n\x00.\x00"
    b"d\x00b\x00")
KHS_ROOT_STATE_IFACE = b"com.nokia.homescreen.state.HsRootState"
KHS_CLIENT_IFACE = b"com.nokia.symbian.IHomeScreenClient"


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


def build_casefold():
    """Rebuild the epoc32/include-style casefold symlink tree so Symbian's
    case-insensitive <HbApplication> / <hbapplication.h> spellings both
    resolve (generated, never committed)."""
    inc_gen = HERE / "inc_gen"
    if inc_gen.exists():
        import shutil
        shutil.rmtree(inc_gen)
    inc_gen.mkdir(parents=True)
    for src_dir in MODULE["incs"] + SYMBIAN_INCS + [IMPORTS / "inc"]:
        if not src_dir.is_dir():
            continue
        for root, dirs, files in os.walk(src_dir):
            rel = Path(root).relative_to(src_dir)
            dst = inc_gen / rel
            dst.mkdir(parents=True, exist_ok=True)
            for f in files:
                src = Path(root) / f
                for alias in (f, f.lower(), f.upper()):
                    link = dst / alias
                    if not link.exists():
                        link.symlink_to(src.resolve())
    return inc_gen


def includes_for():
    # substitutes first: <QObject> etc. must resolve to imports/inc, never to
    # a stray real Qt header; then the casefold tree for the Symbian chain.
    return [IMPORTS / "inc", HERE / "inc_gen"] + list(gb.GENUINE_INCLUDES)


def compile_one(src, obj, incs, defines, extra_flags=()):
    # -fexceptions AFTER the gb flags: main.cpp's genuine body wraps
    # app.exec() in try/catch (Qt builds enable exceptions on Symbian); the
    # link script discards the unwind sections.
    cmd = [gb.compiler_for(src)] + list(gb.COMPILE_FLAGS) + ["-fexceptions"]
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
    build_casefold()
    incs = includes_for()
    defines = list(gb.GENUINE_DEFINES) + ["Q_OS_SYMBIAN"]
    sources = [MODULE["srcpath"] / s for s in MODULE["sources"]] + \
        list(MODULE["extra"]) + \
        [IMPORTS / "qt_stubs.cpp", IMPORTS / "hs_stubs.cpp",
         IMPORTS / "port_shims.cpp"]
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines,
                    extra_flags=["-include",
                                 str(IMPORTS / "hsapplication_prefix.h")])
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
        if sym in ("__divdi3", "_Unwind_Resume",
                   "__gxx_personality_v0"):     # unwinder, bodied in
            continue                            # imports/port_shims.cpp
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
            f"genuine/hsapplication/imports/: {stubs[:12]}\n"
            f"Add an explicit stub unit there (the generated-stub fallback "
            f"is disabled).")
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": [], "imports": [
            {"symbol": s, "provider": p, "ordinal": o}
            for s, p, o in imports]}, indent=1) + "\n")

    thunk_body = ["/* Generated by genuine/hsapplication/"
                  "build_hsapplication.py: PE2 import thunks, one per import "
                  "slot. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    extra_objs = [write_asm(OBJ / f"{name}_thunks.S", "".join(thunk_body))]
    blocks = _dll_blocks(imports)
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    script = HERE / "link_hsapplication.ld"
    all_objs = objs + extra_objs

    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + libgcc().split(":")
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
    ld2 += [str(o) for o in all_objs] + libgcc().split(":")
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    # main.cpp defines int main(int, char**); the qmake EPOCEXE wrapper
    # (hsapplication_glue.cpp) bridges app_main() -> main().
    if not ("main" in symbols or "_Z4mainiPPc" in symbols):
        raise SystemExit(f"[{name}] the genuine main symbol is missing "
                         f"from the linked image")
    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=MODULE["uid3"],
                                     heap_min=0x20000, heap_max=0x2000000))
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

    out = OUT / "HSAPPLICATION.E32"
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
            raise SystemExit(f"[hsapplication] e32read rejected {out}: "
                             f"{r.stdout}{r.stderr}")
        print("[hsapplication] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
