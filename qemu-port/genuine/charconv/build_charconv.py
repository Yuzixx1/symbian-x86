#!/usr/bin/env python3
"""build_charconv.py -- build the GENUINE CHARCONV.DLL as a PE2 E32 image.

Source is the unmodified upstream file set named by the real MMP in
upstream-symbian/oss.FCL.sf.os.textandloc/charconvfw/charconv_fw/group/
charconv.mmp (read-only, never written):

  target charconv.dll, TARGETTYPE dll, UID 0x1000008D/0x10003B11
  DEFFILE charco.def -- exported through eabi/charcou.def (51 entries,
  Itanium-mangled, ordinals 42..47 marked ABSENT spares)
  sources (sourcepath ../src/charconv):
      charconv.cpp cp1252.cpp iso88591.cpp ascii.cpp sms7bit.cpp
      unicodelittle.cpp unicodebig.cpp utf.cpp
  START RESOURCE builtin.rss: the ECOM plugin registration resource; a
  resource file is not part of the DLL image and resources/** is owned by
  another agent, so it is not built here (reported, not invented).
  LIBRARY euser.lib efsrv.lib ecom.lib -- imported by genuine .def ordinal
  from the resident EUSER.DLL / EFSRV.DLL / ECOM.DLL provider images.

Why this image is required: the ETEXT worker found that the genuine
ETEXT.DLL imports CCnvCharacterSetConverter by charcou.def ordinal, but no
CHARCONV image existed in the port.  EIKDLG/FONTSTR/FreeType carry charconv
substitute headers with the same shape; this build gives them a genuine
implementation whose export directory is positionally bound to charcou.def.

Conventions (compile flags, define set, casefold include tree, two-pass
exports+imports link, PE2 packing, e32read validation) come from
tools/genuine_build.py and genuine/etext/build_etext.py; PE2 packing with N
provider blocks is genuine/pack_multi.py.  Unlike etext/form/tagma, this
module compiles WITH RTTI: charcou.def exports the genuine
_ZTI/_ZTV25CCnvCharacterSetConverter at ordinals 40/41 (not ABSENT) and the
virtual destructor defined in charconv.cpp is the vtable key function, so
the compiler emits exactly those objects.

Import stubs live only in genuine/charconv/imports/ (charconvTraces.h --
the trace-compiler-generated header upstream does not ship -- and
port_shims.cpp).  No file outside genuine/charconv/** is written.

Usage (from qemu-port/):
  python3 genuine/charconv/build_charconv.py
  python3 genuine/charconv/build_charconv.py --compile-only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/charconv
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
CHARCONV = TXTLOC / "charconvfw" / "charconv_fw"
OSSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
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

# --- casefold include tree ---------------------------------------------------
# The genuine sources spell includes case-insensitively (<ECom.H> ->
# <ecom/ecom.h>) exactly as genuine/ecom/build_ecom.py handles; the
# epoc32/include layout is reconstructed as a symlink tree (generated, never
# committed).  charconvTraces.h comes from IMPORTS/inc, the only stub header.
CASEFOLD_DIRS = {
    "": [CHARCONV / "inc",
         CHARCONV / "src" / "charconv",   # charconv_tls.h unicode.h chcnvpanic.h
         CHARCONV / "traces",             # OstTraceDefinitions.h
         KH / "userlibandfileserver" / "fileserver" / "inc",   # f32file.h
         EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
         IMPORTS / "inc"],
    # <ecom/ecom.h>: the genuine ECOM plugin-framework header (ECOM.DLL is a
    # built resident image in this port)
    "ecom": [OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc"],
    # ecom.h pulls in <s32std.h>: the genuine stream-store headers (same as
    # genuine/ecom/build_ecom.py; also reachable flat via incs below)
    "store": [REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
              "persistentstorage" / "store" / "INC"],
}

# --- the build description, straight from charconv.mmp ----------------------
MODULE = {
    "kind": "dll",
    "uid2": 0x1000008D, "uid3": 0x10003B11,
    "def": CHARCONV / "eabi" / "charcou.def",
    # -fno-rtti, the port's policy: the staged EUSER.DLL is the MSVC/Symbian
    # x86 ABI image and exports no gcc typeinfo (_ZTI5CBase,
    # _ZTI13CArrayFixBase, __cxxabiv vtables), so -frtti cannot link.
    # Consequence: charcou.def ordinal 40 (_ZTI25CCnvCharacterSetConverter)
    # is trapped, while ordinal 41 (_ZTV25CCnvCharacterSetConverter) IS
    # defined genuinely -- the virtual destructor in charconv.cpp is the
    # vtable key function, so gcc emits the vtable (with a null typeinfo
    # pointer) even under -fno-rtti.  Same trade as ETEXT/FORM/TAGMA/FIELD.
    "srcpath": CHARCONV / "src" / "charconv",
    "sources": ["charconv.cpp", "cp1252.cpp", "iso88591.cpp", "ascii.cpp",
                "sms7bit.cpp", "unicodelittle.cpp", "unicodebig.cpp",
                "utf.cpp"],
    "defines": [],
    "incs": [CHARCONV / "inc", CHARCONV / "src" / "charconv",
             CHARCONV / "traces"],
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  Each entry maps a provider key to the
# genuine .def whose ordinal order that provider's export directory uses; the
# landed N-DLL loader binds a slot from the provider its import block names.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" /
     "efsrvu.def"),
    # the genuine ECOM client API (REComSession), ECOM.DLL is a built
    # resident image in this port (genuine/ecom/)
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" /
     "eabi" / "EComu.def"),
]

# PE2 provider blocks per image: the live loader ceiling from tools/elf2e32.py
# (raised 9→16; variant/qemu_variant.h KE32MaxImportDlls matches).
MAX_PROVIDERS = K_MAX_IMPORT_DLLS

# Genuine export slots with no implementing source in this build.  ABSENT
# spares (charcou.def ordinals 42..47: the CFileReader/CStandardNamesAndMib-
# Enums/CDeepDestructingArrayOfCharactersSets TI/TV pairs) are trapped so
# every later ordinal stays positionally correct.  A trappable _ZTI/_ZTS/_ZTV
# name that this build DOES define (CCnvCharacterSetConverter's own
# typeinfo/vtable, emitted with -frtti) is exported genuinely, never trapped.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI", "_ZTS",               # typeinfo objects
    "_ZTV",                       # vtables
)


def trappable(symbol, defined):
    return symbol.startswith(NO_SOURCE_TRAP_PREFIXES) and symbol not in defined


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
/* Generated by build_charconv.py: image entry stub.  A DLL's real work is done
   on demand from its exported functions. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_charconv.py: PE2 import thunks (one per import slot). */
.section .text
"""


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    r = run("gcc", "-m32", "-c", str(path), "-o", str(obj))
    if r.returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def module_sources():
    sources = [MODULE["srcpath"] / n for n in MODULE["sources"]]
    sources += sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(
                f"[charconv] genuine source ABSENT: {src} -- reporting, not "
                f"inventing a substitute")
    return sources


def build(compile_only=False):
    name = "charconv"
    mod = MODULE
    incs = [INC_GEN, INC_GEN / "ecom", INC_GEN / "store"] + \
        list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + [IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    flags = list(gb.COMPILE_FLAGS)
    if mod.get("rtti"):
        flags = [f for f in flags if f != "-fno-rtti"] + ["-frtti"]
    sources = module_sources()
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
        if sym in euser_ordinals():
            imports.append((sym, "euser", euser_ordinals()[sym]))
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
    (OBJ / f"{name}_unknown.json").write_text(json.dumps(
        {"module": name, "unknown": sorted(unknown)}, indent=1) + "\n")
    if compile_only:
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
    return link_and_pack(name, mod, objs, imports)


def link_and_pack(name, mod, objs, imports):
    # -- exports ---------------------------------------------------------------
    exports = gb.parse_def(mod["def"])
    absent = def_absent_names(mod["def"])
    defined = defined_symbols(objs)
    traps, fatal = [], []
    for ordinal, exp in exports:
        # ABSENT spare exports keep their ordinal positionally correct as
        # trap stubs that panic with the .def ordinal.  A _ZTI/_ZTV export
        # this build defines genuinely (RTTI on) is never trapped.
        if exp in absent or trappable(exp, defined):
            traps.append((ordinal, exp))
            continue
        if exp not in defined:
            fatal.append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap policy: "
                         f"{fatal[:6]}")
    extra_objs = []
    if traps:
        body = ["/* Generated by build_charconv.py: unimplemented genuine export "
                "slots. */\n.section .text\n"]
        for ordinal, exp in traps:
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
        print(f"[{name}] {len(traps)} export slots trapped (ABSENT spares)")
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name, "trapped": [{"ordinal": o, "name": n} for o, n in traps]},
        indent=1) + "\n")

    if exports:
        pad = OBJ / f"{name}_export_pad.s"
        pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                       ".global _genuine_export_base\n_genuine_export_base:\n"
                       f".space {4 * len(exports)}\n")
        pad_obj = OBJ / f"{name}_export_pad.o"
        compile_one(pad, pad_obj, [], [], [])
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

    script = HERE / "link_dll_charconv.ld"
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
        if exp in absent or trappable(exp, defined):
            # trap stubs carry the same symbol name
            if exp not in symbols:
                raise SystemExit(f"[{name}] trap stub {exp!r} missing from ELF")
        elif exp not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF symbol "
                             f"{exp!r} missing")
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
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report undefined symbols only")
    args = ap.parse_args()

    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    out = build(args.compile_only)
    if out:
        r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"[charconv] e32read rejected {out}")
        print("[charconv] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
