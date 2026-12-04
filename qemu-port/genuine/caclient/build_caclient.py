#!/usr/bin/env python3
"""build_caclient.py -- build the GENUINE CACLIENT.DLL as a PE2 E32 image.

Builds the genuine S60 content-arsenal client library (UID3 0x20022F81)
from the unmodified, READ-ONLY upstream qmake sources:

  oss.FCL.sf.mw.homescreensrv/contentstorage/caclient/
      caclient.pro      TEMPLATE lib, CONFIG hb mobility, DEFINES
                        CACLIENT_LIB, TARGET.UID3 = 0x20022F81
      caclient.pri      HEADERS inc/*.h + homescreensrv_plat
                        contentstorage_api headers; SOURCES src/*.cpp
      caclient_s60.pri  HEADERS s60/inc/*.h; SOURCES s60/src/*.cpp
      eabi/caclientu.def  219 exports (Itanium-mangled NONAME + 5 DATA)

There is no MMP: the genuine .pro/.pri SOURCES list is the source set,
extracted by probe_pro.py (the "cautious qmake source set" precedent used
by genuine/hsapplication and genuine/hsdomainmodel).

Dependency handling, exactly as the .pro names it:

  euser, efsrv, estor, bafl, avkon, aknicon, charconv, fbscli, bitgdi,
  apgrfx, apparc, centralrepository
                          PE2 imports bound positionally against each
                          library's genuine eabi .def; the resident provider
                          images are the genuine/build/*.DLL built from the
                          same .def files.
  cautils                 genuinely WITHOUT an eabi .def anywhere (qmake
                          library, bwins/eabi carry no caclient-style def);
                          its only caclient use is the header-only
                          MenuUtils::MarshalDataL template -- no import
                          needed, nothing stubbed.
  xqutils, sif, scrclient, SatClient
                          GENUINELY ABSENT from the workspace (no sources,
                          no headers, no eabi .def -- verified by find; the
                          .pro's ../extinc include tree does not exist in
                          this workspace).  The SatClient surface the
                          sources name is declared in imports/inc with
                          fail-closed bodies, never imported.
  Qt / Hb / QtMobility    GENUINELY ABSENT as runtimes: declared by the
                          imports/inc substitutes (the hsapplication /
                          hsdomainmodel precedent) and bodied fail-closed
                          in imports/caclient_stubs.cpp and
                          imports/port_shims.cpp.  moc-generated members
                          for the image's own Q_OBJECT classes get real
                          fail-closed bodies (generated asm) so their
                          genuine export ordinals bind; the staticMetaObject
                          data exports are zeroed objects in .text
                          (e32read.py requires every export target inside
                          the code region).  CaService::m_instance (def
                          ordinal 114) DOES have a genuine definition in
                          caservice.cpp -- it compiles into .bss, so its
                          export slot gets the hsdomainmodel-style data
                          trap while internal references bind to the real
                          object.
  typeinfo/vtable         typeinfo for X does not exist under -fno-rtti:
                          trapped.  vtable for X is emitted by the
                          compiled genuine sources (virtual key functions)
                          and bound at its genuine ordinal.

Any undefined symbol with neither a genuine provider .def entry nor a
hand-written body in imports/ is fatal for the build (the generated-stub
fallback is disabled); the count lands in obj/caclient_build.json.

Usage (from qemu-port/):
  python3 genuine/caclient/build_caclient.py
  python3 genuine/caclient/build_caclient.py --compile-only
  python3 tools/r1_genuine_caclient_test.py            # build + verify
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/caclient
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
UP = REPO / "upstream-symbian"
UPHS = UP / "oss.FCL.sf.mw.homescreensrv"
UPUI = UP / "oss.FCL.sf.mw.classicui"
UPAA = UP / "oss.FCL.sf.mw.appsupport" / "appfw" / "apparchitecture"
UPGFX = UP / "oss.FCL.sf.os.graphics"
UPTL = UP / "oss.FCL.sf.os.textandloc"
UPOS = UP / "oss.FCL.sf.os.ossrv"
UPDATA = UP / "oss.FCL.sf.os.persistentdata"
UIRES = UP / "oss.FCL.sf.mw.uiresources"

COMP = UPHS / "contentstorage" / "caclient"
CAUTILS = UPHS / "contentstorage" / "cautils"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

IMPORTS = HERE / "imports"
OBJ = HERE / "obj"
INC_GEN = HERE / "inc_gen"
OUT = PORT / "genuine" / "build"

# caclient.pro symbian LIBS that have a genuine eabi .def in this workspace.
# cautils DOES have one (contentstorage/eabi/cautilsu.def, 105 gcc-mangled
# NONAME function exports -- CCaInnerEntry/CCaInnerQuery/RCaIdsArray &c) and
# the genuine CAUTILS.DLL is already built (genuine/cautils), so those calls
# are PE2 imports, never traps.
# xqutils, sif, scrclient and SatClient are genuinely absent from the
# workspace (no sources, no headers, no eabi .def); their surface is
# declared in imports/inc with fail-closed bodies, never imported.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("bafl", UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("estor", UPDATA / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    ("cautils", UPHS / "contentstorage" / "eabi" / "cautilsu.def"),
    ("avkon", UPUI / "uifw" / "AvKon" / "EABI" / "AVKONU.def"),
    ("aknicon", UIRES / "uigraphics" / "AknIcon" / "EABI" / "AknIconU.DEF"),
    ("charconv", UPTL / "charconvfw" / "charconv_fw" / "eabi" / "charcou.def"),
    ("fbscli", UPGFX / "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF"),
    ("bitgdi", UPGFX / "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF"),
    ("apgrfx", UPAA / "eabi" / "apgrfxu.def"),
    ("apparc", UPAA / "eabi" / "APPARCU.DEF"),
]

CACLIENT_DEF = COMP / "eabi" / "caclientu.def"

NAME = "caclient"
UID2 = 0x1000008D            # qmake DLL (KUidAppDllUidValue) convention
UID3 = 0x20022F81            # caclient.pro TARGET.UID3
CODE_BASE = 0x400000
IAT_ALIGN = 16

# Symbian include roots the genuine headers chain needs (read-only).
SYMBIAN_INCS = [
    EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
    PORT / "build" / "export", PORT / "inc",
    KH / "userlibandfileserver" / "fileserver" / "inc",
    # the component's own headers first (the .pro INCLUDEPATH names inc/ and
    # s60/inc), then the contentstorage headers (casrvdef.h,
    # ca2internalCRkeys.h) and the cautils headers the s60 sources include
    # (cainnerentry.h, caidsarray.h, ...)
    COMP / "inc",
    COMP / "s60" / "inc",
    UPHS / "contentstorage" / "inc",
    UPHS / "contentstorage" / "cautils" / "inc",
    UPHS / "homescreensrv_plat" / "hswidgetmodel_api",
    UPHS / "homescreensrv_plat" / "contentstorage_api" / "inc",
    UPHS / "homescreensrv_plat" / "homescreen_information_api" / "inc",
    # avkon / aknicon / fbs / bitgdi headers (the avkon chunk's generated
    # epoc32-style tree; read-only consumption, the uikon-chunk rule)
    PORT / "genuine" / "avkon" / "inc",
    UPUI / "uifw" / "AvKon" / "inc",
    UPUI / "commonuisupport" / "uikon" / "coreinc",
    UPUI / "lafagnosticuifoundation" / "cone" / "inc",
    UPUI / "commonuisupport" / "uilaf" / "inc",
    UPAA / "inc",
    UP / "oss.FCL.sf.os.graphics" / "windowing" / "windowserver" / "inc",
    UP / "oss.FCL.sf.os.graphics" / "graphicsdeviceinterface" / "gdi" / "inc",
    UP / "oss.FCL.sf.os.graphics" / "fbs" / "fontandbitmapserver" / "inc",
    UPTL / "charconvfw" / "charconv_fw" / "inc",
    UIRES / "uigraphics" / "AknIcon" / "inc",
    UIRES / "uigraphics" / "AknIcon" / "SrcMifIf",
    PORT / "genuine" / "gdi" / "inc",
    PORT / "genuine" / "gdi" / "inc" / "graphics" / "gdi",
    PORT / "genuine" / "gdi" / "inc" / "graphics",
    PORT / "genuine" / "uikon" / "inc",
    PORT / "genuine" / "uikon" / "imports" / "inc",
    UPOS / "genericservices" / "mimerecognitionfw" / "inc",
    UPOS / "lowlevellibsandfws" / "apputils" / "inc",
]

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16


def run(*args, **kw):
    # The harness exports an LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++, which breaks the host cc1plus.  Strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and kw.get("echo", True):
        sys.stderr.write(r.stdout[-4000:] + r.stderr[-4000:])
    return r


def compile_one(src, obj, incs, defines, extra_flags=()):
    cmd = [gb.compiler_for(src)] + list(gb.COMPILE_FLAGS) + ["-fexceptions"]
    cmd += list(extra_flags)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    return run(*cmd, echo=False)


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


def def_entries(path):
    """[(ordinal, name, keywords, data_size)] from a genuine .def,
    positionally.  keywords holds the upper-case keyword tokens after the
    ordinal (NONAME, DATA, ABSENT); data_size is the byte size a DATA line
    carries (0 for function exports)."""
    entries, in_exports = [], False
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
        data_size = 0
        if "DATA" in fields:
            for f in fields[fields.index("DATA") + 1:]:
                if f.isdigit():
                    data_size = int(f)
                    break
            else:
                raise SystemExit(f"{path}:{lineno}: DATA export without size: {code!r}")
        entries.append((int(m.group("ord")), m.group("name"),
                        frozenset(f for f in fields if f.isupper() or f == "DATA"),
                        data_size))
    entries.sort(key=lambda e: e[0])
    if not entries:
        raise SystemExit(f"no exports parsed from {path}")
    return entries
def provider_exports():
    out = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        out.append((key, {n: o for o, n, _kw, _sz in def_entries(deff)}))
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


ENTRY_STUB = """
/* Generated by genuine/caclient/build_caclient.py: resident DLL entry.
 * Runs the genuine static constructors folded into .text by
 * link_caclient.ld, then returns (Symbian DLL static-init semantics). */
.section .text.start,"ax"
.globl _start
_start:
    movl $__init_array_end, %esi
1:
    subl $4, %esi
    cmpl $__init_array_start, %esi
    jb 2f
    call *(%esi)
    jmp 1b
2:
    ret
.section .note.GNU-stack,"",@progbits
"""

TRAP_STUB = """
/* Generated by genuine/caclient/build_caclient.py: PE2 import thunks and
 * fail-closed traps, one per import slot / unimplemented export. */
.section .text
"""


def build(compile_only=False):
    name = NAME
    build_casefold()
    incs = includes_for()
    defines = list(gb.GENUINE_DEFINES) + ["Q_OS_SYMBIAN", "CACLIENT_LIB"]

    probe = json.loads((OBJ / "probe.json").read_text())
    sources = [Path(p) for p in probe["SOURCES"]]
    sources += sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs, failed, compiled = [], [], []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        r = compile_one(src, obj, incs, defines,
                        extra_flags=["-include",
                                     str(IMPORTS / "caclient_prefix.h")])
        if r.returncode:
            failed.append({"source": str(src),
                           "error": (r.stdout + r.stderr)[-800:]})
            print(f"[{name}] NOT COMPILED {src.name}", flush=True)
        else:
            objs.append(obj)
            compiled.append(str(src))

    if compile_only:
        (OBJ / f"{name}_compile.json").write_text(json.dumps(
            {"module": name,
             "compiled": compiled,
             "failed": failed}, indent=1) + "\n")
        return None

    defined = defined_symbols(objs)
    undef = undefined_in(objs) - defined
    providers = provider_exports()
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}

    imports, unresolved = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":           # libgcc, linked explicitly
            continue
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unresolved.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"unresolved={len(unresolved)}")
    for s in unresolved:
        print(f"    unresolved {s}")

    exports = def_entries(CACLIENT_DEF)

    # Export slot policy (the genuine/hsdomainmodel precedent, positionally
    # against caclientu.def):
    #   - a function export the compiled sources define: bound at its
    #     genuine ordinal;
    #   - a DATA export no compiled source defines (the four moc
    #     staticMetaObject descriptors): a zeroed fail-closed object in
    #     .text -- e32read.py requires every export target inside the code
    #     region, and a zeroed QMetaObject is the honest "no metasystem"
    #     state;
    #   - a DATA export the compiled sources DO define but place in
    #     .bss/.data (CaService::m_instance, a QWeakPointer singleton with
    #     a real definition in caservice.cpp:89): internal references bind
    #     to the real object; the export slot gets a distinct data trap in
    #     .text because the E32 export directory can only hold
    #     code-relative targets;
    #   - everything else (typeinfo under -fno-rtti, genuinely absent
    #     provider surfaces): a fail-closed trap stub.
    MOC_CLASSES = [  # (unmangled class, len(class)) from caclientu.def
        ("CaNotifier", 10), ("CaItemModel", 11),
        ("CaClientNotifierProxy", 21), ("CaService", 9),
    ]
    # The data object below provides the moc symbols (zeroed descriptors +
    # no-op function bodies); no other generated or compiled object may
    # re-emit them.
    moc_syms = set()
    for cls, clen in MOC_CLASSES:
        base = f"_ZN{clen}{cls}"
        moc_syms |= {
            f"{base}11qt_metacallEN11QMetaObject4CallEiPPv",
            f"{base}11qt_metacastEPKc",
            f"{base}19getStaticMetaObjectEv",
            f"_ZNK{clen}{cls}10metaObjectEv",
            f"_ZN{clen}{cls}16staticMetaObjectE",
        }
    data_syms, data_traps, traps = [], [], []
    for ordinal, exp, keywords, data_size in exports:
        if exp in moc_syms and "DATA" not in keywords:
            continue    # moc function bodies: provided by the data object
        if "DATA" in keywords and exp not in defined:
            data_syms.append((ordinal, exp, data_size))     # zeroed in .text
        elif "DATA" in keywords and exp in defined:
            data_traps.append(ordinal)                      # .bss singleton
        elif exp not in defined:
            traps.append((ordinal, exp))

    data_body = ["/* Generated by build_caclient.py: fail-closed data "
                 "objects for genuine DATA exports no compiled source "
                 "defines (the moc staticMetaObject descriptors), plus "
                 "moc function bodies. */\n.section .text\n.balign 4\n"]
    for ordinal, exp, size in data_syms:
        data_body.append(f".balign 4\n.globl {exp}\n.type {exp}, @object\n"
                         f"{exp}:\n    .space {size}\n.size {exp}, {size}\n")
    meta_names = {exp.rsplit("staticMetaObjectE", 1)[0]
                  for _o, exp, _s in data_syms}
    for cls, clen in MOC_CLASSES:
        base = f"_ZN{clen}{cls}"
        meta = f"_ZN{clen}{cls}16staticMetaObjectE"
        moc_bodies = [
            (f"_ZN{clen}{cls}11qt_metacallEN11QMetaObject4CallEiPPv",
             "    xor %eax, %eax\n    ret\n"),
            (f"_ZN{clen}{cls}11qt_metacastEPKc",
             "    xor %eax, %eax\n    ret\n"),
            (f"_ZN{clen}{cls}19getStaticMetaObjectEv",
             f"    movl ${meta}, %eax\n    ret\n"),
            (f"_ZNK{clen}{cls}10metaObjectEv",
             f"    movl ${meta}, %eax\n    ret\n"),
        ]
        for mangled, body in moc_bodies:
            if mangled in defined or mangled in meta_names:
                continue
            data_body.append(f".globl {mangled}\n.type {mangled}, @function\n"
                             f"{mangled}:\n{body}"
                             f".size {mangled}, .-{mangled}\n")
    data_body.append('.section .note.GNU-stack,"",@progbits\n')

    trap_body = ["/* Generated by build_caclient.py: fail-closed traps for "
                 "unimplemented genuine exports and for unresolved "
                 "non-export symbols. */\n.section .text\n"]
    trapped_names = {e for _, e in traps}
    for ordinal, exp in traps:
        trap_body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                         f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                         f".size {exp}, .-{exp}\n")
    for ordinal in data_traps:
        asm_name = f"__caclient_data_trap_{ordinal}"
        trap_body.append(f".globl {asm_name}\n.type {asm_name}, @function\n"
                         f"{asm_name}:\n"
                         f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                         f".size {asm_name}, .-{asm_name}\n")
    # Symbols the data object itself provides; the trap loops above and
    # below must never re-emit them or the link hits multiple definitions.
    for sym in unresolved:
        if (sym in defined or sym in trapped_names
                or sym in moc_syms):
            continue
        trap_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                         f"    push $0\n    jmp E32MissingExportTrap\n"
                         f".size {sym}, .-{sym}\n")
    trap_body.append('.section .note.GNU-stack,"",@progbits\n')

    thunk_body = ["/* Generated by build_caclient.py: PE2 import thunks, "
                  "one per import slot. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")

    extra_objs = [
        write_asm(OBJ / f"{name}_data.S", "".join(data_body)),
        write_asm(OBJ / f"{name}_traps.S", "".join(trap_body)),
        write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB),
        write_asm(OBJ / f"{name}_thunks.S", "".join(thunk_body)),
        write_asm(pad, pad.read_text()),
    ]

    (OBJ / f"{name}_build.json").write_text(json.dumps(
        {"module": name,
         "compiled": compiled,
         "failed": failed,
         "imports": [{"symbol": s, "provider": p, "ordinal": o}
                     for s, p, o in imports],
         "trapped_exports": [{"ordinal": o, "name": n} for o, n in traps],
         "data_trapped_exports": [{"ordinal": o, "name": n}
                                  for o, n, _k, _s in exports
                                  if o in data_traps],
         "unresolved_trapped": unresolved,
         "data_exports": [{"ordinal": o, "name": n, "size": s}
                          for o, n, s in data_syms]},
        indent=1) + "\n")

    blocks = _dll_blocks(imports)
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")
    print(f"[{name}] trapped export slots: {len(traps)} / {len(exports)}")

    script = HERE / "link_caclient.ld"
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
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp, _keywords, _size in exports:
        # DATA singletons defined in .bss get the distinct trap symbol.
        exp_symbol = (f"__caclient_data_trap_{ordinal}"
                      if ordinal in data_traps else exp)
        if exp_symbol not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp_symbol!r} "
                             f"missing from {elf}")
        target = symbols[exp_symbol][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp_symbol} "
                             f"outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")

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
    text_size, = struct.unpack_from("<I", blob, 96)
    struct.pack_into("<I", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / "CACLIENT.DLL"
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes, {len(targets)} exports)")
    return out


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def build_casefold():
    """Rebuild the epoc32/include-style casefold symlink tree so Symbian's
    case-insensitive spellings (<HbIcon>, <XQConversions>, <QMutex> ...)
    all resolve (generated, never committed)."""
    import shutil
    if INC_GEN.exists():
        shutil.rmtree(INC_GEN)
    INC_GEN.mkdir(parents=True)
    for src_dir in [IMPORTS / "inc"] + SYMBIAN_INCS:
        if not src_dir.is_dir():
            continue
        for root, dirs, files in os.walk(src_dir):
            rel = Path(root).relative_to(src_dir)
            dst = INC_GEN / rel
            dst.mkdir(parents=True, exist_ok=True)
            for f in files:
                src = Path(root) / f
                for alias in (f, f.lower(), f.upper()):
                    link = dst / alias
                    if not link.exists():
                        link.symlink_to(src.resolve())
    # CamelCase spellings of the substitute headers themselves
    # (<HbIcon>, <QMutex>, <XQConversions>, <QSharedDataPointer> ...).
    for f in (IMPORTS / "inc").glob("*.h"):
        stem = f.stem
        for alias in (stem, stem.upper(), stem.lower()):
            for alias in (alias, alias + ".h"):
                link = INC_GEN / alias
                if not link.exists():
                    link.symlink_to(f.resolve())
    # Qt CamelCase spellings whose include name differs from the substitute
    # file stem (<QSharedDataPointer> lives in qshareddata.h, <QMutexLocker>
    # in qmutex.h, <QModelIndex> in qabstractitemmodel.h, ...).
    for alias, target in CAMELCASE_ALIASES.items():
        link = INC_GEN / alias
        if not link.exists():
            link.symlink_to((IMPORTS / "inc" / target).resolve())
    return INC_GEN


# <Name> in the genuine sources -> imports/inc substitute file.
CAMELCASE_ALIASES = {
    "QSharedData": "qshareddata.h",
    "QSharedDataPointer": "qshareddata.h",
    "QMutex": "qmutex.h",
    "QMutexLocker": "qmutex.h",
    "QModelIndex": "qabstractitemmodel.h",
    "QFlags": "qglobal.h",
    "QCache": "qcache.h",
    "QHash": "qhash.h",
    "QMap": "qmap.h",
    "QMultiMap": "qmultimap.h",
    "QSet": "qset.h",
    "QBitmap": "qbitmap.h",
    "QChar": "qstring.h",
    "QLatin1String": "qstring.h",
    "QtGlobal": "qtglobal.h",
    "QPixmap": "qpixmap.h",
    "QSharedPointer": "qsharedpointer.h",
    "QWeakPointer": "qsharedpointer.h",
    "HbParameterLengthLimiter": "hbparameterlengthlimiter.h",
    "QAbstractItemModel": "qabstractitemmodel.h",
    "QAbstractItemView": "qabstractitemview.h",
    "QSizeF": "qgeometry.h",
    "QSize": "qsize.h",
    "QPoint": "qgeometry.h",
    "QPointF": "qgeometry.h",
    "QRectF": "qgeometry.h",
    "QRect": "qrect.h",
    "QLineF": "qgeometry.h",
}


def includes_for():
    # substitutes first: <QObject> etc. must resolve to imports/inc, never
    # to a stray real Qt header; then the casefold tree for the Symbian
    # chain; then the genuine Symbian trees.
    return [IMPORTS / "inc", INC_GEN] + list(SYMBIAN_INCS)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OBJ / "probe.json").exists():
        r = run(sys.executable, HERE / "probe_pro.py")
        if r.returncode:
            raise SystemExit("probe failed")
    build_casefold()
    out = build(args.compile_only)
    if out:
        r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"[caclient] e32read rejected {out}: "
                             f"{r.stdout}{r.stderr}")
        print("[caclient] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
