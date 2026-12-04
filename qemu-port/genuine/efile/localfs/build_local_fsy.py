#!/usr/bin/env python3
"""build_local_fsy.py -- build LOCALFS.FSY, the genuine FAT32 file system as a
PE2 DLL, for the port's local media drive.

Why this image
--------------
Genuine ESTART mounts the local media drive from its compiled-in mapping table
(fileserver/estart/estart.cpp:1527):

    {_S("elocal"), _S("fat"), 0, FS_SCANDRIVE}

This workspace ships the FAT32 file system as fileserver/sfat32 (efat32.mmp,
TARGET efat32.fsy, UID 0 0x100000d6) and no ELOCAL.FSY of its own, and the
port's boot volume is FAT32 (mkfs.fat -F 32 in the boot harnesses), so the file
system ESTART has to mount is the genuine FAT32 one.  Every object below is that
read-only source, compiled by genuine/f32_efsrv_build.py; this script only
compiles the port glue, links, packs and stamps the E32 header.  No file system
logic is written or replaced here.

Import blocks (the mmp's LIBRARY line, one genuine .def each)
-------------------------------------------------------------
  provider  genuine .def                                     resident image
  --------  -----------------------------------------------  ---------------
  euser     kernel/eka/bx86gcc/euseru.def                     EUSER.DLL
  efile     userlibandfileserver/fileserver/eabi/efileu.def    !FileServer image
  hal       halservices/hal/eabi/halu.def                      HAL.DLL
  efsrv     userlibandfileserver/fileserver/eabi/efsrvu.def    EFSRV.DLL

The "efile" block is the one an FSY always has: a file system inherits
CFileSystem/CMountCB/CFileCB/TDrive from the file server and calls its base
implementations.  In this port that provider is the loaded !FileServer image's
own export directory (variant/e32load.cpp, PortEfileProvider), which
genuine/efile/patch_efile_exports.py stamps into EFILE.E32 - the same
arrangement a device has, where EFILE.EXE exports the FSY API.

A symbol that no genuine .def exports stops the build: nothing is stubbed.

Usage (from qemu-port/):
  python3 genuine/efile/localfs/build_local_fsy.py
  python3 genuine/efile/localfs/build_local_fsy.py --check
"""
import argparse
import os
import re
import shlex
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EFILE_DIR = HERE.parent
GEN = EFILE_DIR.parent
PORT = GEN.parent
REPO = PORT.parent
KH = REPO / "kernelhwsrv"
FS = KH / "userlibandfileserver" / "fileserver"
TOOLS = PORT / "tools"
OBJ = HERE / "obj"
BUILD = GEN / "build"
IMAGE = BUILD / "LOCALFS.FSY"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(GEN))
import f32_efsrv_build as f32                     # noqa: E402  (genuine flags)
import genuine_build as gb                        # noqa: E402  (patch_exports)
from pack_multi import pack as pack_multi         # noqa: E402
from mke32 import uid_checksum, crc32_symbian, KImageCrcInitialiser  # noqa: E402

CFLAGS = list(f32.CFLAGS)
CDEFS = list(f32.CDEFS)
PREINCLUDE = list(f32.PREINCLUDE)
INCS = list(f32.INCS)

# efat32.mmp: TARGET efat32.fsy / TARGETTYPE fsy / UID 0 0x100000d6.
# UID1 is forced to KDynamicLibraryUidValue by the DLL patch below.
UID1 = 0x10000079
UID2 = 0x00000000
UID3 = 0x100000D6

PROVIDERS = [
    ("euser", KH / "kernel/eka/bx86gcc/euseru.def"),
    ("efile", FS / "eabi/efileu.def"),
    ("hal",   KH / "halservices/hal/eabi/halu.def"),
    ("efsrv", FS / "eabi/efsrvu.def"),
]

# Served by libgcc, not by a genuine image (the -m32 toolchain's 64-bit
# division helpers; FAT32 sector arithmetic uses them).  Anything else that no
# genuine .def exports fails the build instead of becoming a stub.
RUNTIME_SYMBOLS = {"__divdi3", "__udivdi3", "__moddi3", "__umoddi3"}

# efat32.mmp exports: one EXPORT_C in sfat32/sl_main.cpp.
EXPORTS = [(1, "CreateFileSystem")]

CODE_BASE = 0x400000
IAT_START = 0x40000
LINK_SCRIPT = HERE / "link_fsy.ld"


def tool_env():
    """Drop an inherited LD_LIBRARY_PATH: some shells ship a libstdc++ that
    shadows the one the host gcc needs (GLIBCXX_3.4.32 not found)."""
    return {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}


def run(*args):
    print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    subprocess.run([str(a) for a in args], check=True, env=tool_env())


def capture(*args):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=tool_env(), check=True).stdout


def parse_def(path):
    out = {}
    for line in path.read_text(errors="replace").splitlines():
        line = line.split(";", 1)[0].strip()
        if not line or line.upper().startswith(("EXPORTS", "IMPORTS", "NAME")):
            continue
        m = re.match(r"(\S+)\s+@\s+(\d+)", line)
        if not m:
            raise SystemExit(f"{path}: cannot parse export line {line!r}")
        out[m.group(1)] = int(m.group(2))
    return out


def compile_one(src, dst, cc="gcc"):
    dst.parent.mkdir(parents=True, exist_ok=True)
    run(cc, *CFLAGS, *[f"-D{d}" for d in CDEFS],
        *[f"-include{p}" for p in PREINCLUDE], *[f"-I{p}" for p in INCS],
        "-c", src, "-o", dst)


def compile_asm(src, dst):
    run("gcc", "-m32", "-c", src, "-o", dst)


def patch_fat_table32():
    """Source-view swap for the FAT table (same pattern as
    build_fsy_dll.py's patch_fat_table32): compiles
    genuine/efat32/patched/fat_table32.cpp -- the genuine kernelhwsrv sfat32
    source plus [FATDIAG] RDebug::Printf diagnostics in CAtaFatTable::MountL
    (control flow and return values unchanged) -- with this file's genuine
    F32 flag/define/include set and drops it over the archived
    genuine/obj/F32/fat_table32.o, so the LOCALFS.FSY link below picks up the
    instrumented translation unit.  Always applied: this is the image the
    boot actually mounts, so the [FATDIAG] prints must be in it.
    """
    patched = GEN / "efat32" / "patched" / "fat_table32.cpp"
    dst = GEN / "obj" / "F32" / "fat_table32.o"
    compile_one(patched, dst)
    print(f"[FATDIAG] patched fat_table32.o -> {dst}", flush=True)


def patch_sl_cache():
    """Source-view swap for the directory cache (same pattern as
    patch_fat_table32): compiles genuine/efat32/patched/sl_cache.cpp -- the
    genuine kernelhwsrv sfat32 source plus [DIRDIAG] RDebug::Printf dumps of
    each cache page (pos/size, first 32 bytes hex, decoded 8.3 entries) and
    every ReadL pos/len (control flow and return values unchanged) -- with
    this file's genuine F32 flag/define/include set and drops it over the
    archived genuine/obj/F32/sl_cache.o, so the LOCALFS.FSY link below picks
    up the instrumented translation unit.  Always applied, alongside the
    FATDIAG patch.
    """
    patched = GEN / "efat32" / "patched" / "sl_cache.cpp"
    dst = GEN / "obj" / "F32" / "sl_cache.o"
    compile_one(patched, dst)
    print(f"[DIRDIAG] patched sl_cache.o -> {dst}", flush=True)


def patch_sl_mnt():
    """Source-view swap for the mount common code (same pattern as
    patch_fat_table32): compiles genuine/efat32/patched/sl_mnt.cpp -- the
    genuine kernelhwsrv sfat32 source plus [MNTDIA] RDebug::Printf diagnostics
    in CFatMountCB::FindLeafDirL / DoFindL / ReadDirEntryL (control flow and
    return values unchanged) -- with this file's genuine F32 flag/define/
    include set and drops it over the archived genuine/obj/F32/sl_mnt.o, so
    the LOCALFS.FSY link below picks up the instrumented translation unit.
    Always applied, alongside the FATDIAG and DIRDIAG patches.
    """
    patched = GEN / "efat32" / "patched" / "sl_mnt.cpp"
    dst = GEN / "obj" / "F32" / "sl_mnt.o"
    compile_one(patched, dst)
    print(f"[MNTDIA] patched sl_mnt.o -> {dst}", flush=True)


def undefined(elf):
    return sorted({ln.split()[-1] for ln in
                   capture("nm", "-u", elf).splitlines() if ln.strip()})


def text_size(elf):
    blob = Path(elf).read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    _, shnum, shstr = struct.unpack_from("<HHH", blob, 46)
    secs = [struct.unpack_from("<10I", blob, shoff + i * 40) for i in range(shnum)]
    names = blob[secs[shstr][4]:secs[shstr][4] + secs[shstr][5]]
    for s in secs:
        if names[s[0]:].split(b"\0", 1)[0] == b".text":
            return s[5]
    raise SystemExit(f"no .text in {elf}")


def classify(elf, defs):
    imports = {key: [] for key in defs}
    runtime, unknown, ambiguous = [], [], []
    for sym in undefined(elf):
        owners = [k for k in defs if sym in defs[k]]
        if len(owners) > 1:
            ambiguous.append((sym, owners))
            continue
        if not owners:
            (runtime if sym in RUNTIME_SYMBOLS else unknown).append(sym)
            continue
        imports[owners[0]].append((sym, defs[owners[0]][sym]))
    return imports, runtime, unknown, ambiguous


def stamp_header(path):
    blob = bytearray(path.read_bytes())
    struct.pack_into("<4I", blob, 0, UID1, UID2, UID3,
                     uid_checksum(UID1, UID2, UID3))
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))
    path.write_bytes(blob)


def build():
    patch_fat_table32()
    patch_sl_cache()
    patch_sl_mnt()
    objs_in = sorted((GEN / "obj" / "F32").glob("*.o"))
    if not objs_in:
        raise SystemExit("genuine/obj/F32 is empty: run "
                         "genuine/f32_efsrv_build.py --rebuild first")
    OBJ.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    glue, start = OBJ / "localfs_glue.o", OBJ / "start.o"
    compile_one(str(HERE / "localfs_glue.cpp"), glue, "g++")
    compile_asm(str(HERE / "start.S"), start)
    objs = [str(p) for p in objs_in] + [str(glue), str(start)]
    libgcc = capture("gcc", "-m32", "-print-libgcc-file-name").strip()

    defs = {key: parse_def(path) for key, path in PROVIDERS}
    p1 = OBJ / "pass1.elf"
    run("ld", "-m", "elf_i386", "--emit-relocs", "-T", str(LINK_SCRIPT),
        "--unresolved-symbols=ignore-all", "-o", str(p1), *objs)
    imports, runtime, unknown, ambiguous = classify(p1, defs)
    for key in defs:
        print(f"   {key}: {len(imports[key])} imports", flush=True)
    print(f"   runtime (libgcc): {sorted(runtime)}", flush=True)
    if ambiguous:
        raise SystemExit(f"ambiguous imports (several defs export them): {ambiguous}")
    if unknown:
        raise SystemExit("no genuine .def exports these, so they would have to "
                         f"be stubbed: {unknown}")

    thunks_s = OBJ / "thunks.S"
    with thunks_s.open("w") as f:
        f.write("/* generated by build_local_fsy.py: PE2 import thunks, one jmp\n"
                "   per genuine .def import through its absolute IAT slot. */\n"
                ".section .text\n")
        for key in defs:
            for sym, _ in imports[key]:
                f.write(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                        f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
        f.write('.section .note.GNU-stack,"",@progbits\n')
    compile_asm(str(thunks_s), str(OBJ / "thunks.o"))

    pad_s = OBJ / "export_pad.s"
    pad_s.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                     '.global _genuine_export_base\n_genuine_export_base:\n'
                     f'.space {4 * len(EXPORTS)}\n')
    compile_asm(str(pad_s), str(OBJ / "export_pad.o"))

    elf = BUILD / "LOCALFS.elf"
    link_objs = objs + [str(OBJ / "thunks.o"), str(OBJ / "export_pad.o")]
    slot_ordinals = {}
    slot = 0
    for key in defs:
        for sym, ordv in imports[key]:
            slot_ordinals[sym] = (key, ordv, slot)
            slot += 1
    iat = IAT_START
    for _ in range(6):
        cmd = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(LINK_SCRIPT),
               "-o", str(elf)]
        for sym, (_, _, k) in slot_ordinals.items():
            cmd.append(f"--defsym={sym}_slot={CODE_BASE + iat + 4 * k:#x}")
        run(*cmd, *link_objs, libgcc)
        if text_size(elf) <= iat:
            break
        iat = (text_size(elf) + 0xFFF) & ~0xFFF
    else:
        raise SystemExit("LOCALFS.FSY: code does not fit below the IAT")
    print(f"   linked: .text={text_size(elf):#x}, IAT={iat:#x}, "
          f"{slot} import slots", flush=True)

    symbols = gb.elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, sym in EXPORTS:
        if sym not in symbols:
            raise SystemExit(f"export {ordinal} {sym} not linked")
        off = symbols[sym][0] - CODE_BASE
        if not 0 <= off < iat:
            raise SystemExit(f"export {ordinal} {sym} outside code")
        targets.append(off)
    pad_off = symbols["_genuine_export_base"][0] - CODE_BASE

    blocks = []
    for key in defs:
        if imports[key]:
            blocks.append((key, [o for _, o in imports[key]]))
    tmp = OBJ / "LOCALFS_exe.E32"
    tmp.write_bytes(pack_multi(elf.read_bytes(), blocks, iat, uid3=UID3))
    gb.patch_exports(tmp, pad_off, targets, make_dll=True)
    stamp_header(tmp)
    tmp.replace(IMAGE)
    run(sys.executable, str(TOOLS / "e32read.py"), str(IMAGE), "--quiet")
    print(f"OK: {IMAGE} ({IMAGE.stat().st_size} B, {len(blocks)} import blocks, "
          f"{slot} slots, {len(targets)} exports), e32read PASS", flush=True)


def check():
    if not IMAGE.is_file():
        raise SystemExit(f"missing {IMAGE}")
    subprocess.run([sys.executable, str(TOOLS / "e32read.py"), str(IMAGE),
                    "--quiet"], check=True, env=tool_env())
    blob = IMAGE.read_bytes()
    uid1, uid2, uid3, chk = struct.unpack_from("<4I", blob, 0)
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    flags, = struct.unpack_from("<I", blob, 44)
    ok = (uid1 == UID1 and uid2 == UID2 and uid3 == UID3 and exp_count >= 1
          and (flags & 1))
    print(f"{'PASS' if ok else 'FAIL'}: {IMAGE.name} uid={uid1:#x}/{uid2:#x}/"
          f"{uid3:#x} chk={chk:#x} dll={flags & 1} exports={exp_count}@{exp_off:#x}")
    if not ok:
        raise SystemExit(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="validate the existing image only")
    a = ap.parse_args()
    if a.check:
        check()
        return
    build()
    check()


if __name__ == "__main__":
    main()
