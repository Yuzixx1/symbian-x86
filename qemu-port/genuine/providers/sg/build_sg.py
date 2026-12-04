#!/usr/bin/env python3
"""build_sg.py -- build the GENUINE SG.DLL graphics-resource provider.

`variant/e32load.cpp ResidentKeyFromImportName` normalises the provider name a
PE2 import block carries (`sg.dll` -> key `sg`) and `ResidentLoad` then reads
`\\SG.DLL` from the boot volume, so the image name is what binds it.  The
server imports this provider: FBSERV.E32 carries 6 `sg` slots and FBSCLI.DLL
carries 2 (verified by tools/r1_genuine_sg_provider_test.py, which reads both
PE2 import blocks).  Without SG.DLL the loader reports
"provider sg unavailable r=-1" and FBSERV never runs.

Genuine source of the image (read-only upstream, shallow clone):

  graphicsresourceinterface/group/sgresource_lib.mmp
      TARGETTYPE IMPLIB, UID 0x1000008D 0x102872C5, DEFFILE sgresource.def
      -- i.e. the import library of sgresource.dll; it defines the *UID* and
      the API surface, not code, so it contributes the export table.
  graphicsresourceimplementation/group/sgresource_sw.mmp
      #include <platform/sgresource/sgresource.mmh> -> TARGETTYPE DLL,
      LINKAS sgresource.dll, UID 0x1000008D 0x102872C5, EPOCALLOWDLLDATA
      SOURCE sgdriver.cpp sgdrawable.cpp sgimage.cpp

Export table.  The MMP DEFFILE (`/epoc32/include/platform/def/eabi/
sgresource.def`) is a platform SDK copy and is dangling here, so the order is
taken from the two distributed EABI `u` defs, positionally:

  ordinals 1..14   graphicsresourceinterface/eabi/sgresourceu.def  (RSg* API)
  ordinals 15..19  graphicsresourceimplementation/eabi/sgextensionu.def
                   (SgExtension API, appended after the interface block)

`sgresourceu.def` must keep ordinals 1..14 unchanged: the 6 FBSERV and 2 FBSCLI
import ordinals are 4, 5, 9, 1, 2, 6 and 4, 5, so a shifted table would bind
those callers to the wrong RSg* body.  The SgExtension block is appended rather
than merged at its own 1-based ordinals because both defs start at @ 1 and the
interface API is the one callers import.

The SgExtension slots are trapped, not implemented: their code
(graphicsresourceimplementation/src/sgextension.cpp + sgresource.cpp, per
sgextension.mmp) is a KEXT and includes <kernel/kern_priv.h> -> <nklib.h>,
which this userland include set has no copy of (build fails at
klib.h:27).  A trapped slot is `push <ordinal>; jmp E32MissingExportTrap`, so a
caller panics with the ordinal it asked for instead of running unrelated code.
`--allow-missing-extension` is therefore the default and `--strict-extension`
fails the build instead; `NO_SOURCE_EXPORTS` records the policy in one place.

Conventions are inherited, not re-invented: compile flags/defines/include
roots/CODE_BASE/link scripts from tools/genuine_build.py, N-provider PE2
packing from genuine/pack_multi.py, and the export-directory patch + DLL
UID/flags/CRC sequence from genuine_build.patch_exports (the same sequence
genuine/providers/build_providers.py uses).  Nothing here writes outside
genuine/providers/sg/ (inc/, obj/, imports/ are build artifacts) and
genuine/build/SG.DLL; kernelhwsrv/ and the upstream clones are compiled, never
edited.

Usage (from qemu-port/):
  python3 genuine/providers/sg/build_sg.py
  python3 genuine/providers/sg/build_sg.py --compile-only
  python3 genuine/providers/sg/build_sg.py --strict-extension
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/providers/sg
PORT = HERE.parent.parent.parent                # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
SG = UP / "graphicsresourceservices"
IMPL = SG / "graphicsresourceimplementation"
IFACE = SG / "graphicsresourceinterface"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/link scripts)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- the image -------------------------------------------------------------
KEY = "sg"
NAME = "SG.DLL"
# sgresource.mmh: UID 0x1000008D 0x102872C5, LINKAS sgresource.dll.
UID2 = 0x1000008D
UID3 = 0x102872C5
# sgresource_sw.mmp SOURCEPATH ../src, SOURCE <these three>.
SOURCES = [IMPL / "src" / n
           for n in ("sgdriver.cpp", "sgdrawable.cpp", "sgimage.cpp")]

# --- export table: the two genuine EABI defs, positionally -----------------
EXPORT_DEFS = [
    ("sgresource", IFACE / "eabi" / "sgresourceu.def"),
    ("sgextension", IMPL / "eabi" / "sgextensionu.def"),
]
# Genuine slots with no userland source in this tree (see the module docstring:
# sgextension.cpp/sgresource.cpp are KEXT sources needing <nklib.h>).
NO_SOURCE_EXPORTS = {
    "sgextension": frozenset({
        "_ZN11SgExtension7VersionEv",
        "_ZN11SgExtension14CreateResourceEmRK6TDesC8iRP11DSgResource",
        "_ZN11SgExtension19FindAndOpenResourceEyRP11DSgResource",
        "_ZN11SgExtension19GlobalResourceCountEv",
        "_ZN11SgExtension24GlobalGraphicsMemoryUsedEv",
    }),
}

# --- import providers: the resident DLLs SG may bind against ---------------
# Only EUSER and HAL are resident when SG loads; anything else is a hard error
# rather than a silently unreachable import block.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("hal", KH / "halservices" / "hal" / "eabi" / "halu.def"),
]

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Undefined symbols that are not PE2 imports: libgcc supplies __divdi3, and
# link_sg_dll.ld defines the .init_array bracket that port_stubs.cpp walks.
LINK_PROVIDED = frozenset({"__divdi3", "__init_array_start", "__init_array_end"})

# --- casefold include tree -------------------------------------------------
# Symbian includes are case-insensitive and these sources spell their own
# headers both ways (<sgresource/sgimage.h> and "sgdriver.h"), so the tree is a
# symlink farm of the lowercase name, the lowercase extension and the exact
# spelling.  `sgresource/` spans both the interface and implementation inc
# directories: the interface half owns <sgresource/sgimage.h>, the
# implementation half <sgresource/sgimage_sw.h>, sgdriver_test.h and
# sgdriver_profiling.h, and sgdriver.h includes all four.
ROOT_INC_DIRS = [IFACE / "inc", IMPL / "inc"]
CASEFOLD_DIRS = {
    "": ROOT_INC_DIRS,
    "sgresource": ROOT_INC_DIRS,
    "SgResource": ROOT_INC_DIRS,
}


def run(*args, **kw):
    # The harness exports an LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++; inheriting it breaks the host cc1plus.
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
            if not srcdir.exists():
                raise SystemExit(f"missing include source dir: {srcdir}")
            for f in srcdir.iterdir():
                if not f.is_file():
                    continue
                for alias in (f.name, f.name.lower(),
                              f.stem + f.suffix.lower()):
                    link = d / alias
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())
    # Substitute headers from imports/inc (the pls.h stand-in) are mirrored by
    # relative path, under a name no genuine header already provides.
    src_inc = IMPORTS / "inc"
    if src_inc.exists():
        for f in sorted(src_inc.rglob("*")):
            if not f.is_file():
                continue
            d = INC_GEN / f.relative_to(src_inc).parent
            d.mkdir(parents=True, exist_ok=True)
            link = d / f.name.lower()
            if not link.exists() and not link.is_symlink():
                link.symlink_to(f.resolve())


def includes_for():
    return [INC_GEN] + ROOT_INC_DIRS + list(gb.GENUINE_INCLUDES) + \
        [IMPORTS / "inc"]


def compile_one(src, obj, incs, defines):
    cc = "g++" if src.suffix.lower() in (".cpp", ".cc", ".cxx") else \
        gb.compiler_for(src)
    cmd = [cc] + list(gb.COMPILE_FLAGS)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-w", "-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")


def defined_symbols(objs):
    r = run("nm", "--defined-only", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines()
            if line.strip() and not line.endswith(":")}


def undefined_in(objs):
    r = run("nm", "-u", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines()
            if line.strip() and not line.endswith(":")}


def provider_tables():
    """[(key, {mangled name: 1-based ordinal})] from the genuine .def files."""
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        tables.append((key, {name: ordinal
                             for ordinal, name in gb.parse_def(deff)}))
    return tables


def export_table():
    """[(ordinal, module, mangled name)]: the defs concatenated positionally.

    Both distributed defs number from @ 1, so each module's own numbering is
    verified first (contiguous from 1) and only then flattened to the image
    ordinals, module after module.  A gap or duplicate inside one def is fatal
    here because it would silently renumber every later export.
    """
    table = []
    for module, deff in EXPORT_DEFS:
        if not deff.exists():
            raise SystemExit(f"export def missing for {module}: {deff}")
        entries = gb.parse_def(deff)
        want = list(range(1, len(entries) + 1))
        got = [ordinal for ordinal, _ in entries]
        if got != want:
            raise SystemExit(f"{deff}: ordinals {got} are not 1..{len(want)}")
        for _, name in entries:
            table.append((len(table) + 1, module, name))
    return table


def text_end(elf):
    """End offset (from CODE_BASE) of the .text section of a linked ELF."""
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def elf_symbols(blob):
    """{name: (value, shndx)} from an ELF32-i386 symbol table."""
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


# The E32 header needs an entry offset inside the code section; a resident
# DLL's real work is done on demand through its exports.
ENTRY_STUB = """
/* Generated by build_sg.py: DLL entry stub. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_sg.py: PE2 import thunks. */
.section .text
"""


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def build(compile_only=False, strict_extension=False):
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    incs = includes_for()
    defines = list(gb.GENUINE_DEFINES)
    sources = list(SOURCES) + sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"missing source: {src}")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"sg_{src.stem}_{i}.o"
        print(f"[sg] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines)
        objs.append(obj)

    # -- imports: one PE2 block per provider, slots in IAT order ------------
    undef = undefined_in(objs) - defined_symbols(objs)
    providers = provider_tables()
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym in LINK_PROVIDED:
            continue
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (order[i[1]], i[0]))
    print(f"[sg] undefined={len(undef)} imports={len(imports)} "
          f"other={len(unknown)}")
    for s in unknown:
        print(f"    {s}")
    if compile_only:
        return None
    if unknown:
        raise SystemExit(f"[sg] unresolved symbols with no provider or stub: "
                         f"{unknown[:8]}")

    # -- exports: both genuine EABI defs, positional -------------------------
    exports = export_table()
    defined = defined_symbols(objs)
    traps, fatal = [], []
    for ordinal, module, exp in exports:
        if exp in defined:
            continue
        if exp in NO_SOURCE_EXPORTS.get(module, frozenset()):
            traps.append((ordinal, module, exp))
        else:
            fatal.append((ordinal, module, exp))
    if fatal:
        raise SystemExit(f"[sg] exports with no source and no trap policy: "
                         f"{fatal[:8]} (add them to NO_SOURCE_EXPORTS with a "
                         f"reason)")
    if traps and strict_extension:
        raise SystemExit(f"[sg] --strict-extension: {len(traps)} export "
                         f"slot(s) have no source: "
                         + ", ".join(f"{o}:{n}" for o, _, n in traps))

    # -- export entry points -------------------------------------------------
    # Every export resolves through a generated stub in one of two shapes:
    #
    #   implemented  __sg_exp_<n>: call SgRunStaticConstructors; jmp <def sym>
    #                The port loader does not run a resident DLL's static
    #                initialisers, and gPls' constructor (iMutex.CreateLocal)
    #                has to precede every RSg* body, so the veneer runs them
    #                once on the way in.  The `jmp` target is the genuine
    #                symbol the ABI def names at this ordinal.
    #   trapped      <def sym>: push <n>; jmp E32MissingExportTrap
    #                No userland source exists (KEXT), so the slot is kept --
    #                dropping it would shift every later ordinal -- and panics.
    asm = ["/* Generated by build_sg.py: export entry points. */\n"
           ".section .text\n"]
    veneers = []
    for ordinal, module, exp in exports:
        if exp in defined:
            veneers.append((ordinal, exp))
            asm.append(f".globl __sg_exp_{ordinal}\n"
                       f".type __sg_exp_{ordinal}, @function\n"
                       f"__sg_exp_{ordinal}:\n"
                       f"    call SgRunStaticConstructors\n"
                       f"    jmp {exp}\n"
                       f".size __sg_exp_{ordinal}, .-__sg_exp_{ordinal}\n")
    for ordinal, module, exp in traps:
        asm.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                   f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                   f".size {exp}, .-{exp}\n")
    asm.append('.section .note.GNU-stack,"",@progbits\n')
    extra = [write_asm(OBJ / "sg_exports.S", "".join(asm))]
    if traps:
        print(f"[sg] {len(traps)} export slot(s) trapped (no userland source): "
              + ", ".join(f"{o}:{n}" for o, _, n in traps))
    print(f"[sg] {len(veneers)} export slot(s) veneered through "
          f"SgRunStaticConstructors")

    pad = OBJ / "sg_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / "sg_export_pad.o"
    compile_one(pad, pad_obj, incs, defines)

    entry_obj = write_asm(OBJ / "sg_entry.S", ENTRY_STUB)
    # One thunk per import slot, in IAT order: the thunk jumps through the PE2
    # slot, which the loader overwrites with that provider's export address.
    thunks = [THUNK_STUB]
    for sym, _, _ in imports:
        thunks.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                      f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunks.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / "sg_thunks.S", "".join(thunks))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    # Own script, not gb.LINK_SCRIPTS["dll"]: it additionally folds .init_array
    # into .data (link_sg_dll.ld) so the gPls constructor can be run by the
    # export veneers.
    script = HERE / "link_sg_dll.ld"
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj] + extra
    print("[sg] import blocks: "
          + ", ".join(f"{k}:{len(v)}" for k, v in blocks))

    # -- pass 1: measure .text (IAT slots are ABS symbols, not yet defined) --
    pass1 = OBJ / "sg_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] \
        + [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit("[sg] pass1 link failed")

    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[sg] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slot(s) from {len(blocks)} provider(s), "
          f"ends {iat_start + 4 * len(imports):#x})")

    # -- final link: IAT slots are absolute symbols at CODE_BASE+iat_start ---
    elf = OBJ / "sg.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit("[sg] final link failed")

    # -- export directory: every .def line -> its entry point's code offset --
    # ordinal n of the concatenated table must land on the symbol that the same
    # position of the same genuine def names, and a veneered slot must jump at
    # exactly that symbol's address -- otherwise a caller's ordinal would reach
    # the wrong RSg* body.
    symbols = elf_symbols(elf.read_bytes())
    targets, rows = [], []
    for ordinal, module, exp in exports:
        if exp not in symbols:
            raise SystemExit(f"[sg] export {ordinal} ({module}) {exp} absent "
                             f"from the linked ELF")
        body = symbols[exp][0] - CODE_BASE
        entry = f"__sg_exp_{ordinal}" if exp in defined else exp
        if entry not in symbols:
            raise SystemExit(f"[sg] export {ordinal} entry point {entry} absent "
                             f"from the linked ELF")
        target = symbols[entry][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[sg] export {ordinal} {exp} at code+{target:#x} "
                             f"outside the code region [0,{iat_start:#x})")
        targets.append(target)
        rows.append({"ordinal": ordinal, "module": module, "name": exp,
                     "entry": entry, "target": target, "body": body,
                     "trapped": exp not in defined})
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit("[sg] export pad overlaps the IAT")
    (OBJ / "sg_exports.json").write_text(json.dumps(
        {"key": KEY, "image": NAME, "uid2": UID2, "uid3": UID3,
         "code_base": CODE_BASE, "iat": iat_start,
         "defs": [{"module": m, "def": str(d)} for m, d in EXPORT_DEFS],
         "imports": [{"name": n, "provider": p, "ordinal": o}
                     for n, p, o in imports],
         "exports": rows}, indent=1) + "\n")

    # -- pack: PE2 image with N provider blocks, then make it a DLL ----------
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

    out = OUT / NAME
    out.write_bytes(blob)
    print(f"[sg] exports={len(targets)} dir at code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")

    r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
    if r.returncode:
        raise SystemExit(f"[sg] e32read rejected {out}")
    print(f"[sg] e32read: OK")
    print(f"OK {out} ({out.stat().st_size} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report unresolved symbols only")
    ap.add_argument("--strict-extension", action="store_true",
                    help="fail instead of trapping the SgExtension slots")
    args = ap.parse_args()
    out = build(args.compile_only, args.strict_extension)
    return 0 if out or args.compile_only else 1


if __name__ == "__main__":
    raise SystemExit(main())
