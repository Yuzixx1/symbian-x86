#!/usr/bin/env python3
"""build_casoftwareregistry.py -- build the GENUINE CASOFTWAREREGISTRY.DLL
(the content-storage software registry provider, UID3 0x2002DCF5) as a PE2
E32 DLL.

From the unmodified upstream qmake sources (read-only):

  upstream-symbian/oss.FCL.sf.mw.homescreensrv/contentstorage/
      casoftwareregistry/casoftwareregistry.pro
          TEMPLATE = lib, CONFIG += hb
          symbian: TARGET.UID2 = 0x1000008D, TARGET.UID3 = 0x2002DCF5
          DEFINES += CACLIENT_LIB
          include(../../common.pri)           (INCLUDEPATH . = $$PWD/inc)
          include(casoftwareregistry.pri)     (SOURCES ./src/*.cpp)
          symbian: include(casoftwareregistry_s60.pri)
                       (HEADERS ./s60/inc/*.h, SOURCES ./s60/src/*.cpp,
                        INCLUDEPATH ./s60/inc ../inc ../cautils/inc)
          LIBS += -leuser -lbafl -lestor -lscrclient -lsifnotification
                  -lxqutils -lPlatformEnv -lefsrv -lcautils

There is no MMP: casoftwareregistry is qmake-built, so the genuine
.pro/.pri SOURCES/HEADERS/INCLUDEPATH/DEFINES/LIBS lists (parsed by
probe_pro.py into obj/probe.json) are the source set -- the same rule the
genuine/hsmenuservice, genuine/caappscanner, genuine/hsapplication and
genuine/hsdomainmodel chunks applied.  The !symbian: stub .pri
(casoftwareregistry_stub.pri, the desktop stub sources) is excluded by the
probe's scope rule; the genuine Symbian private implementation (s60/src)
is what the genuine DLL carries, so that is what is compiled.

Dependency handling, exactly as the .pro names it:

  euser                    PE2 imports against the genuine kernelhwsrv
                           kernel/eka bx86gcc/euseru.def (User::LeaveIfError,
                           User::Leave, CleanupStack, RDebug::Printf via the
                           QDebug substitute, User::Panic for the traps).
  efsrv                    PE2 imports against the genuine kernelhwsrv
                           userlibandfileserver/fileserver
                           eabi/efsrvu.def (RFs::Connect/Volume,
                           TVolumeInfo ctor -- the drive-info surface of
                           entryDetailsL).
  cautils                  PE2 imports against the genuine
                           contentstorage/eabi/cautilsu.def
                           (MenuUtils::InitTextResolverSymbianL -- the text
                           resolver bootstrap entryDetailsL calls).

  bafl/estor/scrclient/sifnotification/xqutils/PlatformEnv
                           GENUINELY ABSENT from the workspace (no built
                           runtime, no eabi .def -- verified by find; the
                           .pro names them but the unmodified sources never
                           import their surface, except SCR/SIF/Hb/XQ, whose
                           substitute headers and fail-closed bodies live in
                           imports/ -- the caappscanner/hsmenuservice
                           recipe).  No import provider may carry them.

Qt / Hb                   GENUINELY ABSENT from the workspace: the surface
                           the genuine sources name is declared by
                           imports/inc/ substitutes and bodied fail-closed
                           in imports/qt_stubs.cpp / imports/hb_stubs.cpp.
                           The moc-generated signal bodies for the two
                           image-local signals
                           (CaUninstallNotifier::progressChange,
                           CaUninstallObserver::signalprogressChange) are
                           supplied empty in imports/hs_stubs.cpp.

Export handling: every entry of the genuine
eabi/casoftwareregistryu.def keeps its genuine ordinal.  Bodies come from
the compiled genuine sources; an entry with no compiled body (moc slots such
as qt_metacall/qt_metacast/getStaticMetaObject/metaObject, the moc metadata
DATA16 staticMetaObject members, vtable/typeinfo data, and the
source-defined static-data members m_instance/mInstance whose export target
is outside this port's code-only export directory) points at
E32MissingExportTrap -- it never receives fabricated logic.  Every entry is
checked positionally against the genuine .def.  The three ordinals the
genuine HSMENUSERVICEPROVIDER.DLL imports -- 23
(CaSoftwareRegistry::create), 33 (CaUninstallNotifier::getLastNotification)
and 45 (CaSoftwareRegistry::createUninstallNotifier) -- are compiled from
the genuine src/casoftwareregistry.cpp and src/cauninstallnotifier.cpp and
are never trapped.

Import stubs live ONLY in genuine/casoftwareregistry/imports/.  Any
undefined symbol with neither a genuine provider .def entry nor a
hand-written body in imports/ is fatal (the generated-stub fallback is
disabled); the counts are recorded in obj/casoftwareregistry_build.json.

Usage (from qemu-port/):
  python3 genuine/casoftwareregistry/probe_pro.py
  python3 genuine/casoftwareregistry/build_casoftwareregistry.py \
      [--compile-only]
  python3 tools/r1_genuine_casoftwareregistry_test.py   # probe+build+verify
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/casoftwareregistry
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
UP = REPO / "upstream-symbian"
UPHS = UP / "oss.FCL.sf.mw.homescreensrv"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N provider blocks)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

COMP = UPHS / "contentstorage" / "casoftwareregistry"
CSAPI = UPHS / "homescreensrv_plat" / "contentstorage_api" / "inc"
CS = UPHS / "contentstorage"

IMPORTS = HERE / "imports"
OBJ = HERE / "obj"
OUT = PORT / "genuine" / "build"

# euser, efsrv and cautils are the .pro LIBS that have a genuine eabi .def
# in this workspace; they carry every Symbian symbol the unmodified sources
# import.  euser is also the port's fail-closed trap/debug surface.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi"
     / "efsrvu.def"),
    ("cautils", CS / "eabi" / "cautilsu.def"),
]

NAME = "casoftwareregistry"
UID2 = 0x1000008D                    # KDynamicLibraryUidValue (qmake lib)
CODE_BASE = gb.CODE_BASE             # 0x400000
IAT_ALIGN = 16
ENTRY_STUB = """/* Generated by build_casoftwareregistry.py: resident DLL entry stub. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

# Symbian include roots the genuine headers chain needs (read-only).
SYMBIAN_INCS = [
    EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
    PORT / "build" / "export", PORT / "inc",
    KH / "userlibandfileserver" / "fileserver" / "inc",
    CSAPI,                                     # genuine contentstorage_api
    CS / "inc",                                # genuine casrvdef.h
    CS / "cautils" / "inc",                    # genuine cautils.h +
                                               # caarraycleanup.inl
    UPHS / "contentstorage" / "casrv" / "casrvmgr" / "inc",
]

# Def-export slots this port cannot give a compiled body (and the reason):
# data slots (RTTI/vtable/moc metadata) and static data members -- the port's
# export directory binds code targets only (variant/e32load.cpp:506), and a
# -fno-rtti, no-moc build emits none of the metadata.  The moc slots below
# (qt_metacall/qt_metacast/metaObject/getStaticMetaObject of the two genuine
# Q_OBJECT classes) are generated by moc in the genuine build; no moc exists
# here, so they keep their genuine ordinal at a fail-closed trap.
TRAP_SYMBOLS = {
    "_ZN18CaSoftwareRegistry16staticMetaObjectE",  # moc metadata, DATA16
    "_ZN19CaUninstallNotifier16staticMetaObjectE",  # moc metadata, DATA16
    "_ZN18CaSoftwareRegistry11qt_metacallEN11QMetaObject4CallEiPPv",
    "_ZN18CaSoftwareRegistry11qt_metacastEPKc",
    "_ZN18CaSoftwareRegistry19getStaticMetaObjectEv",
    "_ZNK18CaSoftwareRegistry10metaObjectEv",
    "_ZN19CaUninstallNotifier11qt_metacallEN11QMetaObject4CallEiPPv",
    "_ZN19CaUninstallNotifier11qt_metacastEPKc",
    "_ZN19CaUninstallNotifier19getStaticMetaObjectEv",
    "_ZNK19CaUninstallNotifier10metaObjectEv",
}
TRAP_PREFIXES = ("_ZTI", "_ZTS", "_ZTV")        # RTTI/vtable data slots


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


def includes_for():
    # substitutes first: <QObject> etc. must resolve to imports/inc, never to
    # a stray real Qt header (there is none in the workspace anyway).
    return [IMPORTS / "inc", COMP, COMP / "inc", COMP / "s60" / "inc"] + \
        SYMBIAN_INCS


def compile_one(src, obj, incs, defines):
    cmd = [gb.compiler_for(src)] + list(gb.COMPILE_FLAGS)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-include", str(IMPORTS / "casoftwareregistry_prefix.h")]
    cmd += ["-c", str(src), "-o", str(obj)]
    return run(*cmd, echo=False)


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def, positionally."""
    entries, in_exports = [], False
    for lineno, line in enumerate(
            Path(path).read_text(errors="replace").splitlines(), 1):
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
            raise SystemExit(f"{path}:{lineno}: unparseable EXPORTS line: "
                             f"{code!r}")
        fields = code.split()
        entries.append((int(m.group("ord")), m.group("name"),
                        "ABSENT" in fields))
    entries.sort(key=lambda e: e[0])
    if not entries:
        raise SystemExit(f"no exports parsed from {path}")
    return entries


def nm_set(*args):
    r = run("nm", *args, echo=False)
    return {p[-1] for p in (l.split() for l in r.stdout.splitlines()) if p}


def nm_types(objs):
    """symbol -> nm type letter, over the given objects."""
    r = run("nm", "--defined-only", *[str(o) for o in objs], echo=False)
    out = {}
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) == 3:
            out[parts[2]] = parts[1]
    return out


def defined_symbols(objs):
    return nm_set("--defined-only", *[str(o) for o in objs])


def undefined_in(objs):
    return nm_set("-u", *[str(o) for o in objs])


def provider_exports():
    out = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        out.append((key, {n: o for o, n, _ in def_entries(deff)}))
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
    text = next(s for s in sections
                if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def elf_symbols(blob):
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
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode(
                "utf-8", "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(
        ["gcc", "-m32", "-print-libgcc-file-name"], text=True,
        env=env).strip()


def _dll_blocks(imports):
    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    return blocks


def build(compile_only=False):
    name = NAME
    probe = json.loads((OBJ / "probe.json").read_text())[name]
    if probe["template"] != "lib":
        raise SystemExit(f"[{name}] probe TEMPLATE is "
                         f"{probe['template']!r}, expected lib")
    uid3 = int(probe["uid3"], 16)
    sources = [Path(p) for p in probe["sources"]]
    stub_sources = sorted(IMPORTS.glob("*.cpp"))
    for src in sources + stub_sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    incs = includes_for()
    # .pro DEFINES (CACLIENT_LIB) exactly as probed, plus the port's
    # genuine-header set and Q_OS_SYMBIAN (the hsapplication recipe; the
    # substitute qglobal.h also sets it).
    defines = list(gb.GENUINE_DEFINES) + list(probe["defines"]) + \
        ["Q_OS_SYMBIAN"]

    objs, compiled, failed = [], [], []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_g{i:02d}_{src.stem}.o"
        r = compile_one(src, obj, incs, defines)
        if r.returncode:
            failed.append({"source": str(src),
                           "error": (r.stdout + r.stderr)[-800:]})
            print(f"[{name}] NOT COMPILED {src.name}", flush=True)
        else:
            compiled.append(str(src))
            objs.append(obj)
            print(f"[{name}] compiled {src.name}", flush=True)
    if failed:
        # A genuine source that does not compile against the substitute
        # surface is reported, never rewritten -- fail here so the gap is
        # visible.
        for f in failed:
            print(f"[{name}] ---- {Path(f['source']).name} ----")
            print(f["error"], flush=True)
        raise SystemExit(f"[{name}] {len(failed)} genuine source(s) did not "
                         f"compile; the substitute surface in imports/ must "
                         f"cover them (report, do not rewrite sources)")

    if compile_only:
        (OBJ / f"{name}_compile.json").write_text(json.dumps(
            {"module": name, "compiled": compiled, "failed": failed},
            indent=1) + "\n")
        print(f"[{name}] compile-only: {len(compiled)} compiled")
        return None

    for i, src in enumerate(stub_sources):
        obj = OBJ / f"{name}_s{i:02d}_{src.stem}.o"
        if compile_one(src, obj, incs, defines).returncode:
            raise SystemExit(f"[{name}] port stub compile failed: {src}")
        objs.append(obj)

    defined = defined_symbols(objs)
    undef = undefined_in(objs) - defined
    providers = provider_exports()
    order = {k: i for i, (k, _) in enumerate(PROVIDER_DEFS)}

    imports, unresolved = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":
            continue                            # libgcc
        for pkey, table in providers:
            if pkey != name and sym in table:
                imports.append((sym, pkey, table[sym]))
                break
        else:
            unresolved.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"unresolved={len(unresolved)}")
    if unresolved:
        raise SystemExit(
            f"[{name}] {len(unresolved)} undefined symbol(s) have neither a "
            f"genuine provider def nor a hand-written body in "
            f"genuine/casoftwareregistry/imports/: {unresolved[:12]}")

    exports = def_entries(COMP / "eabi" / "casoftwareregistryu.def")

    # Every export slot keeps its genuine ordinal.  Bodies from the compiled
    # genuine sources; everything else traps (fail-closed, never fabricated).
    # Source-defined static DATA members (m_instance, mInstance) have a real
    # body but live in .bss: the port's export directory binds code targets
    # only (variant/e32load.cpp:506), so their slot gets an "<name>__ordtrap"
    # alias trap while the compiled body keeps serving the DLL's own code.
    symtypes = nm_types(objs)
    traps, aliases, fatal = [], [], []
    for ordinal, exp, absent in exports:
        if exp in defined and symtypes.get(exp, "t") in "tTwW":
            continue
        if exp in defined:
            aliases.append((ordinal, exp))       # data/static slot
        elif absent or exp in TRAP_SYMBOLS or exp.startswith(TRAP_PREFIXES):
            traps.append((ordinal, exp))
        else:
            fatal.append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{name}] def exports with no compiled body and no "
                         f"trap policy: {fatal[:8]}")

    trap_body = ["/* Generated by build_casoftwareregistry.py: fail-closed "
                 "traps for genuine export slots with no compiled body in "
                 "this port. */\n.section .text\n"]
    for ordinal, exp in traps:
        trap_body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                         f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                         f".size {exp}, .-{exp}\n")
    for ordinal, exp in aliases:
        trap_body.append(f".globl {exp}__ordtrap\n.type {exp}__ordtrap, "
                         f"@function\n{exp}__ordtrap:\n"
                         f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                         f".size {exp}__ordtrap, .-{exp}__ordtrap\n")
    trap_body.append('.section .note.GNU-stack,"",@progbits\n')
    extra = [write_asm(OBJ / f"{name}_traps.S", "".join(trap_body)),
             write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)]

    thunk_body = ["/* Generated by build_casoftwareregistry.py: PE2 import "
                  "thunks. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    extra.append(write_asm(OBJ / f"{name}_thunks.S", "".join(thunk_body)))

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    extra.append(write_asm(pad, pad.read_text()))

    (OBJ / f"{name}_build.json").write_text(json.dumps(
        {"module": name, "uid3": probe["uid3"],
         "compiled": compiled, "failed": failed,
         "imports": [{"symbol": s, "provider": p, "ordinal": o}
                     for s, p, o in imports],
         "trapped_exports": [{"ordinal": o, "name": n} for o, n in traps],
         "alias_traps": [{"ordinal": o, "name": n} for o, n in aliases]},
        indent=1) + "\n")
    print(f"[{name}] compiled={len(compiled)} imports={len(imports)} "
          f"trapped_exports={len(traps)} alias_traps={len(aliases)}",
          flush=True)
    for pkey, _ in PROVIDER_DEFS[1:]:
        n = sum(1 for s, p, _ in imports if p == pkey)
        print(f"[{name}] imports from {pkey}: {n}")

    blocks = _dll_blocks(imports)
    for pkey, ords in blocks:
        print(f"[{name}] import block {pkey}: {len(ords)} slot(s)")
    script = HERE / "link_casoftwareregistry.ld"
    all_objs = objs + extra
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT {iat_start:#x}")

    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    # Export directory: positional, one entry per genuine def ordinal.
    # Compiled code bodies point at their ELF address; trap/data slots point
    # at their trap stub (the plain-name stub for absent/metadata slots, the
    # "<name>__ordtrap" alias for source-defined static data).
    targets = []
    for ordinal, exp, _ in exports:
        if exp in symbols:
            value, _ = symbols[exp]
            target = value - CODE_BASE
            if 0 <= target < iat_start:
                targets.append(target)
                continue
        elif not any(a == exp for _, a in aliases):
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} has no ELF "
                             f"symbol and no trap stub")
        stub = f"{exp}__ordtrap" if any(a == exp for _, a in aliases) else exp
        if stub not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r}: trap stub "
                             f"{stub} missing")
        target = symbols[stub][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} trap outside "
                             f"code")
        targets.append(target)
        print(f"[{name}] export {ordinal} {exp}: data/metadata slot -> trap "
              f"(genuine ordinal kept)")
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=uid3))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, UID2, uid3,
                     uid_checksum(KDynamicLibraryUidValue, UID2, uid3))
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
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / "CASOFTWAREREGISTRY.DLL"
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes, {len(targets)} exports)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true")
    args = ap.parse_args()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    r = run(sys.executable, HERE / "probe_pro.py")
    if r.returncode:
        raise SystemExit(f"[{NAME}] probe failed")
    out = build(args.compile_only)
    if out:
        r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"[{NAME}] e32read rejected {out}: "
                             f"{r.stdout}{r.stderr}")
        print(f"[{NAME}] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
