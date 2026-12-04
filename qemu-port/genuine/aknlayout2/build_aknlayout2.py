#!/usr/bin/env python3
"""build_aknlayout2.py -- build the GENUINE AknLayout2 scalable-layout
ECOM plugin 10281F13.DLL (UID2 0x10009D8D, UID3 0x10281F13, PLUGIN
targettype) as a PE2 E32 image.

Sources are the unmodified files named by the genuine generated MMP
upstream-symbian/oss.FCL.sf.mw.uiresources/layouts/aknlayout2/generated/
Nhd_akn_app/layoutinst_nhd.mmp (LayoutInst_Nhd customisation DLL: the
Elaf/Abrw/Apac NHD portrait and landscape pack instances plus the CDL
font and display-layout-metrics instances).  The mmp's last SOURCE line
names ../../decodelib/AknLayout2ScalableDecode.cpp; that path does not
exist in this tree, the genuine decode source is
layouts/aknlayout2/DecodeLib/AknLayout2ScalableDecode.cpp (the file the
CdlCompiler command recorded in the mmp header compiles), so it is
appended explicitly below.

Conventions (compile flags, define set, include roots, two-pass IAT
link, PE2 packing, export-directory patch, e32read validation) come from
genuine/fonts/freetype/build_freetype.py via genuine/caappscanner/
build_caappscanner.py.

Gaps (missing Symbian library objects such as CDLENGINE.DLL /
AKNLAYOUT2SCALABLE.DLL, which no genuine build exists for in this tree)
are supplied ONLY as local stubs under imports/, compiled into the DLL;
the CDL customisation data tables themselves stay unmodified.
"""
import argparse
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # genuine/aknlayout2
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
AKN = UIRES / "layouts" / "aknlayout2"
MMP_DIR = AKN / "generated" / "Nhd_akn_app"
MMP = MMP_DIR / "layoutinst_nhd.mmp"

NAME = "aknlayout2"
OUT_NAME = "10281F13.DLL"
UID2 = 0x10009D8D            # KUidDll / ECOM plugin UID2
UID3 = 0x10281F13            # the plugin implementation UID
IAT_ALIGN = 16
CODE_BASE = 0x400000
OBJ = HERE / "obj"
INC_GEN = HERE / "inc"                  # generated casefold include tree
IMPORTS_INC = HERE / "imports" / "inc"  # owned substitutes, win over upstream
OUT = PORT / "genuine" / "build"

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import pack_multi  # noqa: E402
import genuine_build as gb  # noqa: E402
from mke32 import (  # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

# The sole EXPORT_C in the plugin source set (layoutinst_nhd.cpp); ECOM
# resolves a plugin DLL through ImplementationGroupProxy at ordinal 1.
EXPORTS = [(1, "_Z24ImplementationGroupProxyRi")]

DECODE_SRC = AKN / "DecodeLib" / "AknLayout2ScalableDecode.cpp"

CLASSICUI = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
AVKON_DEF_INC = CLASSICUI / "classicui_plat" / "ui_framework_definitions_api" / "inc"
UILAF_INC = CLASSICUI / "commonuisupport" / "uilaf" / "inc"

# Casefold include tree, the proven genuine/uikon/build_uikon.py pattern:
# rebuild the epoc32/include layout under INC_GEN (generated, not committed)
# so Symbian's case-insensitive spellings and subdirectory includes resolve.
CASEFOLD_DIRS = {
    "": [
        MMP_DIR,                     # pack/instance headers
        AKN / "generated_inc",       # exported CDL common/custom headers
        AKN / "generated",           # ../adaptation_layer_*.h, dllinstances.hrh
        UIRES / "uiresources_plat" / "cdl_api" / "inc",   # CdlTypes.h, CdlEngDef.h
        UIRES / "layouts" / "cdl" / "inc",                # CdlDef.h, CdlVer.h
        UIRES / "uiresources_plat" / "layout_data_api" / "inc",
        UIRES / "uiresources_plat" / "layout_system_private_api" / "inc",
        UIRES / "uiresources_pub" / "layout_id_definitions_api" / "inc",  # AknLayout2Id.h
        UIRES / "uiresources_pub" / "font_definition_api" / "inc",  # fontids.hrh
        AVKON_DEF_INC,               # avkon.hrh, akndef.hrh
        UILAF_INC,                   # uikon.hrh (flat: no uiklaf/ subdir)
        PORT / "genuine" / "gdi" / "inc",  # gdi.h (read-only reuse)
        PORT / "genuine" / "gdi" / "imports" / "inc",
        PORT / "genuine" / "fonts" / "freetype" / "imports" / "inc",  # s32std.h etc.
        PORT / "genuine" / "uikon" / "imports" / "inc",    # badesca.h etc.
        PORT / "genuine" / "ecom" / "imports" / "inc",
    ],
    "uiklaf/private": [UILAF_INC],   # <uiklaf/private/pluginuid.hrh>
    "ecom": [PORT / "genuine" / "ecom" / "inc",
             REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
             "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc"],  # <ecom/...>
}

INCS = [IMPORTS_INC, INC_GEN] + list(gb.GENUINE_INCLUDES)


def build_include_tree():
    for sub, dirs in CASEFOLD_DIRS.items():
        target_dir = INC_GEN / sub
        target_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if not srcdir.is_dir():
                continue
            files += sorted(f for f in srcdir.iterdir()
                            if f.is_file() and f.suffix.lower()
                            in (".h", ".hrh", ".inl"))
            # child directories (e.g. ecom/inc/ecom -> <ecom/ecom.h>)
            for d in srcdir.iterdir():
                if d.is_dir() and not (target_dir / d.name).exists()                         and not (target_dir / d.name).is_symlink():
                    (target_dir / d.name).symlink_to(d.resolve())
        for f in files:
            link = target_dir / f.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(f.resolve())
        for f in files:
            for alias in (f.name.lower(), f.stem.lower() + f.suffix,
                          f.stem.lower() + f.suffix.lower(),
                          f.stem.upper() + f.suffix.upper()):
                link = target_dir / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())
# __X86GCC__ selects TFuncPtr for TProxyNewLPtr in ecom/implementationproxy.h
# (the ABI the generated layoutinst_nhd.cpp initialiser is written for).
DEFINES = list(gb.GENUINE_DEFINES) + ["__X86GCC__"]

# Provider .def files for the PE2 import blocks: genuine EABI/bx86 defs
# only.  CDL-engine / aknlayout2scalable gaps are NOT providers -- they
# are stubbed locally under imports/ (see module docstring).
KH = REPO / "kernelhwsrv"
PROVIDER_DEFS = [
    ("euser", KH / "kernel" / "eka" / "bx86gcc" / "euseru.def"),
    # The 15 AknLayoutScalableDecodeSupport calls are genuine API, all
    # present in the upstream EABI def: import them from the real DLL name.
    ("aknlayout2scalable",
     UIRES / "layouts" / "aknlayout2" / "EABI" /
     "AknLayout2ScalableU.DEF"),
]

ENTRY_STUB = """/* Generated by build_aknlayout2.py: DLL entry stub.  A PLUGIN DLL does
   no work at load; the E32 header only needs a valid entry offset. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_aknlayout2.py: PE2 import thunks, one per IAT slot. */
.section .text
"""


def run(*args, echo=True):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)   # harness libstdc++ breaks host g++
    r = subprocess.run([str(a) for a in args], capture_output=True,
                       text=True, env=env)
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
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                                "replace")
            if name and shndx:
                result[name] = value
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


def defined_symbols(objs):
    r = run("nm", "--defined-only", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def undefined_symbols(objs):
    r = run("nm", "-u", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", path, "-o", obj).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def libgcc():
    return Path(run("gcc", "-m32", "-print-libgcc-file-name",
                    echo=False).stdout.strip())


def build(compile_only=False):
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    # The mmp names ../../decodelib/AknLayout2ScalableDecode.cpp, which
    # does not exist here; the genuine decode source is DECODE_SRC.
    sources = [s for s in mmp_sources(MMP) if "decodelib" not in str(s.parent)]
    sources += [DECODE_SRC]
    sources += sorted(p for p in (HERE / "imports").glob("*.cpp"))
    for s in sources:
        if not s.exists():
            raise SystemExit(f"missing source: {s}")
    n_stub = sum(1 for s in sources if s.parent == HERE / "imports")
    print(f"[{NAME}] {MMP.name}: {len(sources)} sources "
          f"({len(sources) - n_stub} genuine, {n_stub} owned stubs)")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{NAME}_{src.stem}_{i}.o"
        print(f"[{NAME}] compile {src.relative_to(REPO)}")
        cc = "g++" if src.suffix.lower() in (".cpp", ".cc", ".cxx") else "gcc"
        cmd = [cc] + gb.COMPILE_FLAGS
        cmd += [f"-I{inc}" for inc in INCS]
        cmd += [f"-D{d}" for d in DEFINES]
        cmd += ["-c", src, "-o", obj]
        if run(*cmd).returncode:
            raise SystemExit(f"compile failed: {src}")
        objs.append(obj)

    undef = undefined_symbols(objs) - defined_symbols(objs)
    providers = []
    for key, deff in PROVIDER_DEFS:
        table = {}
        for ordinal, exp in gb.parse_def(deff):
            table.setdefault(exp, ordinal)
        providers.append((key, table))
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":
            continue  # provided by libgcc
        for key, table in providers:
            if sym in table:
                imports.append((key, sym, table[sym]))
                break
        else:
            unknown.append(sym)
    provider_order = {key: i for i, (key, _) in enumerate(PROVIDER_DEFS)}
    imports.sort(key=lambda imp: (provider_order[imp[0]], imp[1]))
    print(f"[{NAME}] imports: {len(imports)} from providers, "
          f"{len(unknown)} unresolved")
    for s in unknown:
        print(f"    unresolved {s}")
    if compile_only:
        return None
    if unknown:
        raise SystemExit(f"[{NAME}] unresolved symbols with no provider/stub")

    # exports: ordinal 1 only (ImplementationGroupProxy); positional
    # ordinal/target checks happen in tools/r1_genuine_aknlayout2_test.py.
    defined = defined_symbols(objs)
    missing = [(o, e) for o, e in EXPORTS if e not in defined]
    if missing:
        raise SystemExit(f"[{NAME}] exports missing from objects: {missing}")

    pad = OBJ / f"{NAME}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(EXPORTS)}\n")
    pad_obj = OBJ / f"{NAME}_export_pad.o"
    cc_cmd = ["gcc"] + gb.COMPILE_FLAGS + ["-c", pad, "-o", pad_obj]
    if run(*cc_cmd).returncode:
        raise SystemExit("export pad compile failed")
    entry_obj = write_asm(OBJ / f"{NAME}_entry.S", ENTRY_STUB)
    thunk_body = [THUNK_STUB]
    for _, sym, _ in imports:
        thunk_body.append(
            f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
            f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / f"{NAME}_thunks.S", "".join(thunk_body))
    blocks = []
    for key, _, ordinal in imports:
        if not blocks or blocks[-1][0] != key:
            blocks.append((key, []))
        blocks[-1][1].append(ordinal)

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj]
    pass1 = OBJ / f"{NAME}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", script,
           "--unresolved-symbols=ignore-all", "-o", pass1,
           *all_objs, libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{NAME}] pass1 link failed")
    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{NAME}] text end {text_end(pass1):#x} -> IAT {iat_start:#x} "
          f"({len(imports)} slots)")
    elf = OBJ / f"{NAME}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", script, "-o", elf]
    ld2 += [f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}"
            for k, (_, sym, _) in enumerate(imports)]
    ld2 += [*all_objs, libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{NAME}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in EXPORTS:
        if exp not in symbols:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp} not in ELF")
        target = symbols[exp] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{NAME}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=UID3))
    struct.pack_into("<4I", blob, 0,
                     KDynamicLibraryUidValue, UID2, UID3,
                     uid_checksum(KDynamicLibraryUidValue, UID2, UID3))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into(f"<{len(targets)}I", blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<I", blob, 96)
    struct.pack_into("<I", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off])))
    out = OUT / OUT_NAME
    out.write_bytes(blob)
    print(f"[{NAME}] exports={len(targets)} dir=code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile and report imports; no link/pack")
    args = ap.parse_args()
    out = build(compile_only=args.compile_only)
    if out:
        r = run(sys.executable, PORT / "tools" / "e32read.py", out)
        if r.returncode:
            raise SystemExit(f"[{NAME}] e32read rejected {out}")
        print(f"[{NAME}] e32read OK")


if __name__ == "__main__":
    main()
