#!/usr/bin/env python3
"""build_hsdomainmodel.py -- build the genuine S60 homescreen support DLLs.

Builds HSDOMAINMODEL.DLL (UID3 0x20022F38) and HSUTILS.DLL (0x20022F3C) from
the unmodified, READ-ONLY upstream qmake sources:

  oss.FCL.sf.app.homescreen/homescreenapp/hsdomainmodel/{hsdomainmodel.pro,
      hsdomainmodel.pri}   -> 27 sources, 31 headers
  oss.FCL.sf.app.homescreen/homescreenapp/hsutils/{hsutils.pro,hsutils.pri}
                           -> 18 sources, 19 headers

There is no MMP: the genuine .pro/.pri SOURCES/HEADERS lists are the source
set, extracted by probe_pro.py (the "cautious qmake source set" precedent).
Nothing under kernelhwsrv/, upstream-symbian/ or another agent's directory is
written; every hand-written unit lives in genuine/hsdomainmodel/imports/.

Runtime situation (honest): Qt, Hb, QtMobility serviceframework/systeminfo and
XQService/XQAIW are GENUINELY ABSENT from this workspace -- no built runtime
and no eabi .def exist for them anywhere (verified by find).  The genuine
sources that name those APIs are compiled against fail-closed substitute
headers in imports/inc (the hsapplication precedent).  A genuine source whose
API surface the substitutes do not cover is reported, not rewritten; its
export slots remain at their genuine ordinals and point at
E32MissingExportTrap -- they never receive fabricated logic.  Every export
slot is checked positionally against the genuine EABI .def.

Usage (from qemu-port/):
  python3 genuine/hsdomainmodel/probe_pro.py
  python3 genuine/hsdomainmodel/build_hsdomainmodel.py [--compile-only]
  python3 tools/r1_genuine_hsdomainmodel_test.py
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/hsdomainmodel
PORT = HERE.parent.parent
REPO = PORT.parent
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
UP = REPO / "upstream-symbian"
UPAPP = UP / "oss.FCL.sf.app.homescreen" / "homescreenapp"
UPHS = UP / "oss.FCL.sf.mw.homescreensrv"
UPUI = UP / "oss.FCL.sf.mw.classicui"
UPOS = UP / "oss.FCL.sf.os.ossrv"
UPAA = UP / "oss.FCL.sf.mw.appsupport" / "appfw" / "apparchitecture"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb            # noqa: E402
import pack_multi                     # noqa: E402
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll)

IMPORTS = HERE / "imports"
OBJ = HERE / "obj"
OUT = PORT / "genuine" / "build"
DOMAIN = UPAPP / "hsdomainmodel"
UTILS = UPAPP / "hsutils"
INC_GEN = HERE / "inc_gen"

# Provider .defs that exist in this tree.  Qt/Hb/Mobility/XQ are absent and
# are deliberately NOT listed (see docstring).
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "bx86" / "efsrvu.def"),
    ("caclient", UPHS / "contentstorage" / "caclient" / "eabi" / "caclientu.def"),
    ("hsdomainmodel", DOMAIN / "eabi" / "hsdomainmodelu.def"),
    ("hsutils", UTILS / "eabi" / "hsutilsu.def"),
]

MODULES = {
    "hsdomainmodel": {
        "name": "hsdomainmodel", "kind": "dll", "uid2": 0x1000008D,
        "uid3": 0x20022F38, "def": DOMAIN / "eabi" / "hsdomainmodelu.def",
        "pro": DOMAIN / "hsdomainmodel.pro", "srcpath": DOMAIN / "src",
    },
    "hsutils": {
        "name": "hsutils", "kind": "dll", "uid2": 0x1000008D,
        "uid3": 0x20022F3C, "def": UTILS / "eabi" / "hsutilsu.def",
        "pro": UTILS / "hsutils.pro", "srcpath": UTILS / "src",
    },
}

# Symbian include roots the genuine headers chain needs (read-only).
SYMBIAN_INCS = [
    EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
    PORT / "build" / "export", PORT / "inc",
    KH / "userlibandfileserver" / "fileserver" / "inc",
    UPHS / "homescreensrv_plat" / "contentstorage_api" / "inc",
    UPHS / "homescreensrv_plat" / "homescreen_information_api" / "inc",
    UPAPP / "inc", UPAPP / "hsutils" / "inc", UPAPP / "hsdomainmodel" / "inc",
    UPAPP / "serviceproviders" / "hsmenuserviceprovider" / "inc",
    UPUI / "commonuisupport" / "uikon" / "coreinc",
    UPUI / "lafagnosticuifoundation" / "cone" / "inc",
    UPAA / "inc", UPUI / "commonuisupport" / "uilaf" / "inc",
    UP / "oss.FCL.sf.os.graphics" / "windowing" / "windowserver" / "inc",
    UP / "oss.FCL.sf.os.graphics" / "graphicsdeviceinterface" / "gdi" / "inc",
    UP / "oss.FCL.sf.os.textandloc" / "textrendering" / "textformatting" / "inc",
    UP / "oss.FCL.sf.os.textandloc" / "textrendering" / "texthandling" / "inc",
    UP / "oss.FCL.sf.os.textandloc" / "fontservices" / "fontstore" / "inc",
    PORT / "genuine" / "gdi" / "inc", PORT / "genuine" / "uikon" / "inc",
    UPOS / "genericservices" / "s60compatibilityheaders" / "starter",
    UPOS / "genericservices" / "mimerecognitionfw" / "inc",
    UPOS / "genericservices" / "activebackupclient" / "inc",
    UPOS / "lowlevellibsandfws" / "apputils" / "inc",
]

CODE_BASE = gb.CODE_BASE
IAT_ALIGN = 16
ENTRY_STUB = """
/* Generated by build_hsdomainmodel.py: resident DLL entry stub. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""


def run(*args, **kw):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and kw.get("echo", True):
        sys.stderr.write(r.stdout[-4000:] + r.stderr[-4000:])
    return r


def build_casefold():
    """Rebuild the epoc32/include-style casefold tree (generated)."""
    import shutil
    if INC_GEN.exists():
        shutil.rmtree(INC_GEN)
    INC_GEN.mkdir(parents=True)
    # Substitute Qt/Hb/Mobility headers first; CamelCase spellings resolve to
    # their lowercase counterparts (the Qt spelling is case-insensitive).
    qt_classes = {}
    for f in (IMPORTS / "inc").glob("*.h"):
        qt_classes[f.name.lower()] = f
        qt_classes[f.name.lower()[:-3]] = f
    srcs = list(DOMAIN.glob("src/*.cpp")) + list(DOMAIN.glob("inc/*.h")) + \
        list(UTILS.glob("src/*.cpp")) + list(UTILS.glob("inc/*.h"))
    spellings = set()
    for p in srcs + list(DOMAIN.glob("inc/*.h")) + list(UTILS.glob("inc/*.h")) + \
            list((UPHS / "homescreensrv_plat").rglob("*.h")) + \
            list((UPAPP / "inc").glob("*.h")):
        for m in re.finditer(r'#\s*include\s*[<"]([^>"]+)[>"]',
                             p.read_text(errors="replace")):
            spellings.add(m.group(1))
    for name, target in qt_classes.items():
        for alias in (name, name.upper(), name.lower()):
            link = INC_GEN / alias
            if not link.exists():
                link.symlink_to(target)
    # CamelCase spellings that live in a differently-named stub header.
    explicit_aliases = {
        "QGraphicsWidget": "qgraphics.h", "QGraphicsSceneMouseEvent": "qgraphicsscenemouseevent.h",
        "QGraphicsSceneResizeEvent": "qgraphicsscenemouseevent.h",
        "QMap": "qmap.h", "QSizePolicy": "qsizepolicy.h", "QRect": "qrect.h",
        "QFlags": "qflags.h", "QSharedPointer": "qsharedpointer.h",
        "QMetaType": "qmetatype.h", "QMetaObject": "qobject.h",
        "QFile": "qfile.h", "QEvent": "qevent.h", "QCoreApplication": "qcoreapplication.h",
    }
    for spelling, fname in explicit_aliases.items():
        target = IMPORTS / "inc" / fname
        if target.exists():
            for alias in (spelling, spelling + ".h"):
                link = INC_GEN / alias
                if not link.exists():
                    link.symlink_to(target)
    for spelling in spellings:
        if "/" in spelling:
            continue
        key = spelling.lower()
        target = qt_classes.get(key) or qt_classes.get(key + ".h")
        if target:
            for alias in (spelling, spelling + ".h"):
                link = INC_GEN / alias
                if not link.exists():
                    link.symlink_to(target)
    return INC_GEN


def includes_for():
    return [IMPORTS / "inc", INC_GEN] + list(SYMBIAN_INCS)


def compile_one(src, obj, incs, defines, extra_flags=()):
    cmd = [gb.compiler_for(src)] + list(gb.COMPILE_FLAGS)
    cmd += ["-std=gnu++98", "-fpermissive"] + list(extra_flags)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    return run(*cmd, echo=False)


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def, positionally."""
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
        entries.append((int(m.group("ord")), m.group("name"),
                        "ABSENT" in fields or "DATA" in fields))
    entries.sort(key=lambda e: e[0])
    if not entries:
        raise SystemExit(f"no exports parsed from {path}")
    return entries


def nm_set(*args):
    r = run("nm", *args)
    return {p[-1] for p in (l.split() for l in r.stdout.splitlines()) if p}


def defined_symbols(objs):
    return nm_set("--defined-only", *[str(o) for o in objs])


def undefined_in(objs):
    return nm_set("-u", *[str(o) for o in objs])


def provider_exports():
    out = []
    for key, deff in PROVIDER_DEFS:
        if deff.exists():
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
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40) for i in range(shnum)]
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
        if sec[1] != 2:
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


def _dll_blocks(imports):
    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    return blocks


def build_module(key, mod, sources_by_module, compile_only=False):
    name = mod["name"]
    incs = includes_for()
    defines = list(gb.GENUINE_DEFINES) + ["Q_OS_SYMBIAN"]
    genuine = sources_by_module[key]["sources"]
    prefix = IMPORTS / "hsdomainmodel_prefix.h"
    compiled, failed = [], []
    objs = []
    for i, src in enumerate(Path(p) for p in genuine):
        obj = OBJ / f"{name}_g{i:02d}_{src.stem}.o"
        r = compile_one(src, obj, incs, defines,
                        extra_flags=["-include", str(prefix)])
        if r.returncode:
            failed.append({"source": str(src), "error": (r.stdout + r.stderr)[:1800]})
            print(f"[{name}] NOT COMPILED {src.name} (absent Qt/Hb/Mobility/XQ surface)",
                  flush=True)
        else:
            compiled.append(str(src))
            objs.append(obj)
            print(f"[{name}] compiled {src.name}", flush=True)

    if compile_only:
        (OBJ / f"{name}_compile.json").write_text(json.dumps(
            {"module": name, "compiled": compiled, "failed": failed}, indent=1) + "\n")
        print(f"[{name}] compile-only: {len(compiled)} compiled, "
              f"{len(failed)} not compiled")
        return None, failed

    # hand-written port stubs (always compiled)
    for i, src in enumerate(sorted(IMPORTS.glob("*.cpp"))):
        obj = OBJ / f"{name}_s{i:02d}_{src.stem}.o"
        r = compile_one(src, obj, incs, defines,
                        extra_flags=["-include", str(prefix)])
        if r.returncode:
            raise SystemExit(f"[{name}] port stub compile failed: {src}\n"
                             f"{r.stdout}{r.stderr}")
        objs.append(obj)

    defined = defined_symbols(objs)
    undef = undefined_in(objs) - defined
    providers = provider_exports()
    order = {k: i for i, (k, _) in enumerate(PROVIDER_DEFS)}

    imports, unresolved = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":
            continue
        for pkey, table in providers:
            if pkey != name and sym in table:
                imports.append((sym, pkey, table[sym]))
                break
        else:
            unresolved.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))

    exports = def_entries(mod["def"])
    # Every export slot stays at its genuine ordinal.  Genuine bodies from the
    # compiled sources are used where present; everything else traps.
    traps = []
    for ordinal, exp, absent in exports:
        if absent or exp not in defined:
            traps.append((ordinal, exp))

    trap_body = ["/* Generated by build_hsdomainmodel.py: fail-closed traps "
                 "for unimplemented genuine exports. */\n.section .text\n"]
    export_target_name = {}
    for ordinal, exp in traps:
        # DATA exports (static singletons, vtables) live in .bss; the E32
        # export directory can only hold code-relative targets, so they get a
        # distinct trap in .text rather than a bogus data offset.
        is_data = any(o == ordinal and ab for o, _, ab in exports)
        asm_name = f"__hs_data_trap_{ordinal}" if is_data else exp
        export_target_name[ordinal] = asm_name
        trap_body.append(f".globl {asm_name}\n.type {asm_name}, @function\n{asm_name}:\n"
                         f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                         f".size {asm_name}, .-{asm_name}\n")
    # Unresolved non-export symbols (Qt/Hb/Mobility glue the substitutes do
    # not body) get the same fail-closed trap, never a fabricated body.
    for sym in unresolved:
        if sym in defined or any(sym == e for _, e in traps):
            continue
        trap_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                         f"    push $0\n    jmp E32MissingExportTrap\n"
                         f".size {sym}, .-{sym}\n")
    trap_body.append('.section .note.GNU-stack,"",@progbits\n')
    extra = [write_asm(OBJ / f"{name}_traps.S", "".join(trap_body)),
             write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)]

    thunk_body = ["/* Generated by build_hsdomainmodel.py: PE2 import "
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
        {"module": name, "compiled": compiled, "failed": failed,
         "imports": [{"symbol": s, "provider": p, "ordinal": o}
                     for s, p, o in imports],
         "trapped_exports": [{"ordinal": o, "name": n} for o, n in traps],
         "unresolved_trapped": unresolved}, indent=1) + "\n")
    print(f"[{name}] compiled={len(compiled)} failed={len(failed)} "
          f"imports={len(imports)} trapped_exports={len(traps)} "
          f"unresolved={len(unresolved)}", flush=True)

    blocks = _dll_blocks(imports)
    for pkey, ords in blocks:
        print(f"[{name}] import block {pkey}: {len(ords)} slot(s)")
    script = HERE / "link_hsdomainmodel.ld"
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
    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue,
                     mod["uid2"], mod["uid3"],
                     uid_checksum(KDynamicLibraryUidValue, mod["uid2"], mod["uid3"]))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | KImageDll)

    targets = []
    for ordinal, exp, _ in exports:
        sym_name = export_target_name.get(ordinal, exp)
        if sym_name not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {sym_name!r} missing ELF symbol")
        target = symbols[sym_name][0] - CODE_BASE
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

    out = OUT / f"{name.upper()}.DLL"
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes, {len(targets)} exports)")
    return out, failed


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true")
    ap.add_argument("--only", choices=list(MODULES))
    args = ap.parse_args()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    build_casefold()
    probe_file = OBJ / "probe.json"
    sources_by_module = json.loads(probe_file.read_text())
    total_failed = []
    for key, mod in MODULES.items():
        if args.only and key != args.only:
            continue
        out, failed = build_module(key, mod, sources_by_module, args.compile_only)
        total_failed += failed
        if out and not args.compile_only:
            r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
            if r.returncode:
                raise SystemExit(f"[{key}] e32read rejected {out}: "
                                 f"{r.stdout}{r.stderr}")
            print(f"[{key}] e32read: OK")
    if not args.compile_only:
        print(f"OVERALL: {len(total_failed)} genuine source(s) not compiled "
              f"(absent Qt/Hb/Mobility/XQ runtime; slots trapped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
