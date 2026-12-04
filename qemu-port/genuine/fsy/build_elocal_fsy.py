#!/usr/bin/env python3
"""Build ELOCAL.FSY -- the genuine Symbian FAT16 local file system -- from the
unmodified kernelhwsrv/ sources, as a real PE2 DLL image.

Source of truth (kernelhwsrv/ is READ-ONLY: nothing here writes into it):

  userlibandfileserver/fileserver/sfat/elocal.mmp
      TARGET elocal.fsy / TARGETTYPE fsy / UID 0 0x100000d6 / unpagedcode
      SOURCEPATH ../sfat + 22 SOURCE files (the non-WINS branch of the MMP)
      USERINCLUDE ../sfat ../sfat/inc ../sfile
      LIBRARY efsrv.lib euser.lib efile.lib (+ hal.lib in the non-WINS branch)
  userlibandfileserver/fileserver/sfat/*.cpp          the file system itself
  userlibandfileserver/fileserver/sfat/inc/sl_std.h   FAT16 block/dir layer
  userlibandfileserver/fileserver/inc/f32fsys.h       the FSY ABI (CFileSystem)
  userlibandfileserver/fileserver/sfat/elocal.mmp     ordinal 1 == CreateFileSystem
      (userlibandfileserver/fileserver/sfat/sl_main.cpp:39)

The WINS branch of the MMP compiles `swins/elocal.cpp`, which is the Windows
emulator port (CreateFile/ReadFile on the host) and is NOT a file system; the
non-WINS branch above is the on-target FAT16 FSY, and that is what this builds.

Imports are the genuine EABI .def import tables of the four images the MMP's
LIBRARY line names, one PE2 import block each:

  provider  genuine .def                                   resident image
  --------  ---------------------------------------------  ------------------
  euser     kernel/eka/bx86gcc/euseru.def                   EUSER.DLL
  efile     userlibandfileserver/fileserver/eabi/efileu.def  !FileServer (EFILE)
  hal       halservices/hal/eabi/halu.def                    HAL.DLL
  efsrv     userlibandfileserver/fileserver/eabi/efsrvu.def  EFSRV.DLL

Every undefined symbol of the genuine objects must be exported by one of those
four defs; a symbol that is in none of them stops the build unless it is one of
the documented runtime symbols supplied by port glue / libgcc.  Nothing is
stubbed to a returning-success placeholder: a slot either names a genuine
ordinal or the build fails.

Exports are the MMP's, positional: ordinal 1 == CreateFileSystem.

Usage (from qemu-port/):
  python3 genuine/fsy/build_elocal_fsy.py               # -> genuine/fsy/build/ELOCAL.FSY
  python3 genuine/fsy/build_elocal_fsy.py --compile-only
  python3 genuine/fsy/tests/test_build_contract.py
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GEN = HERE.parent
PORT = GEN.parent
REPO = PORT.parent
KH = REPO / "kernelhwsrv"
FS = KH / "userlibandfileserver" / "fileserver"
TOOLS = PORT / "tools"
OBJ = HERE / "obj"
OUT = HERE / "build"
IMAGE = OUT / "ELOCAL.FSY"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(GEN))

# The define set, preinclude and SDK include order are the ones the rest of the
# genuine F32 family is built with (genuine/f32_efsrv_build.py, which builds the
# EFAT32/EFSRV/EFILE objects).  Importing them keeps one source of truth.
import f32_efsrv_build as f32               # noqa: E402
import genuine_build as gb                  # noqa: E402  (patch_exports, elf_symbols)
from pack_multi import pack as pack_multi    # noqa: E402
from mke32 import uid_checksum, crc32_symbian, KImageCrcInitialiser  # noqa: E402

CDEFS = list(f32.CDEFS)
CFLAGS = list(f32.CFLAGS)
PREINCLUDE = list(f32.PREINCLUDE)
SDK = Path(f32.SDK)      # exported EKA2 SDK headers the component is built against

# elocal.mmp (non-WINS): USERINCLUDE ../sfat ../sfat/inc ../sfile, plus the
# component-wide group/inc paths.  sfat32's include dirs are deliberately NOT on
# the path: both components ship an sl_std.h and this build must get FAT16's.
INCS = [p for p in f32.INCS if "sfat32" not in p]
_inc_at = INCS.index(str(FS / "inc")) + 1
INCS[_inc_at:_inc_at] = [str(FS / "sfat"), str(FS / "sfat" / "inc")]

# elocal.mmp: TARGET elocal.fsy / TARGETTYPE fsy / UID 0 0x100000d6.
TARGET_NAME = "ELOCAL.FSY"
UID1 = 0x10000079          # KDynamicLibraryUidValue: an FSY is a DLL image
UID2 = 0x00000000          # elocal.mmp `UID 0 0x100000d6`
UID3 = 0x100000D6          # elocal.mmp UID3

# elocal.mmp SOURCE list, verbatim and in MMP order.
SOURCES = [
    "fat_config.cpp", "sl_cache.cpp", "sl_dir.cpp",
    "sl_disk.cpp", "sl_drv.cpp", "sl_file.cpp",
    "sl_fmt.cpp", "sl_fsy.cpp", "sl_main.cpp", "sl_mnt.cpp",
    "sl_utl.cpp", "sl_vfat.cpp", "sl_bpb.cpp",
    "sl_scan.cpp", "sl_check.cpp",
    "sl_fat16.cpp", "sl_mnt16.cpp", "sl_fatcache.cpp", "fat_table.cpp",
    "ram_fat_table.cpp",
    "sl_leafdir_cache.cpp",
    "sl_dir_cache.cpp",
]

# MMP LIBRARY line, one genuine .def per image.  Order here only decides which
# provider a symbol goes to when several defs export it; AMBIGUOUS below records
# the (currently empty) set where that is allowed to happen.
PROVIDERS = [
    ("euser", KH / "kernel" / "eka" / "bx86gcc" / "euseru.def"),
    ("efile", FS / "eabi" / "efileu.def"),
    ("hal",   KH / "halservices" / "hal" / "eabi" / "halu.def"),
    ("efsrv", FS / "eabi" / "efsrvu.def"),
]

# Symbols served by libgcc instead of a genuine image: the compiler's 64-bit
# division helpers, which the port's -m32 toolchain takes from libgcc.a.  Nothing
# else may fall through: a symbol that no genuine .def exports and that is not
# listed here stops the build (see classify()).
RUNTIME_SYMBOLS = {
    "__divdi3": "libgcc",
    "__udivdi3": "libgcc",
    "__moddi3": "libgcc",
    "__umoddi3": "libgcc",
}

# Symbols more than one def exports AND that the genuine objects actually use.
# Empty today (the only def overlap, RFs proxy-drive, is unused by FAT16).  A
# new entry here is a decision, not a default: name the provider to use.
AMBIGUOUS = {}

# elocal.fsy's export table (TARGETTYPE fsy with one EXPORT_C in sl_main.cpp).
EXPORTS = [(1, "CreateFileSystem")]

MMP = FS / "sfat" / "elocal.mmp"
CAPABILITY_HEADER = SDK / "e32capability.h"

CODE_BASE = 0x400000
IAT_START = 0x40000       # PE2 slots at 0x440000.. stay below .data @ 0x500000
LINK_SCRIPT = HERE / "link_dll_fsy.ld"


def mmp_metadata():
    """(vendor id, capability bit mask) from elocal.mmp and its .mmh includes.

    A genuine E32 header carries iSid = { secure id, VendorId, capabilities }
    (genuine EUSER.DLL: 0x100039e5 / 0x70000001 / 0xfffff).  elocal.mmp states
    VENDORID 0x70000001 and pulls the capability list in through
    `#include "../group/f32caps.mmh"`, whose `CAPABILITY TCB ProtServ DiskAdmin
    AllFiles PowerMgmt CommDD` line is the file server's set.  The bit numbers
    are ECapability's own values, read from the SDK's e32capability.h.
    """
    text = MMP.read_text(errors="replace")
    vendor = re.search(r"^\s*VENDORID\s+(0x[0-9A-Fa-f]+|\d+)", text, re.M)
    if not vendor:
        raise SystemExit(f"{MMP}: no VENDORID line")
    caps = None
    for mmh in re.findall(r'#include\s+"([^"]+\.mmh)"', text):
        body = (FS / "sfat" / mmh).resolve().read_text(errors="replace")
        found = re.search(r"^\s*CAPABILITY\s+(.+)$", body, re.M)
        if found:
            caps = found.group(1).split("//")[0].split()
            break
    if not caps:
        raise SystemExit(f"{MMP}: no CAPABILITY line in its .mmh includes")
    numbers = {name: int(value) for name, value in
               re.findall(r"ECapability(\w+)\s*=\s*(\d+)",
                          CAPABILITY_HEADER.read_text(errors="replace"))}
    unknown = [c for c in caps if c not in numbers]
    if unknown:
        raise SystemExit(f"{CAPABILITY_HEADER}: unknown capability name(s) {unknown}")
    mask = 0
    for name in caps:
        mask |= 1 << numbers[name]
    return int(vendor.group(1), 0), mask


def tool_env():
    """Environment for the toolchain: drop an inherited LD_LIBRARY_PATH.

    Some shells (and every harness shipping its own libstdc++) export a library
    path that shadows the host libstdc++ gcc needs, which fails as
    'GLIBCXX_3.4.32 not found'.  The toolchain only needs the system paths.
    """
    return {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}


def run(*args, **kw):
    print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    kw.setdefault("env", tool_env())
    r = subprocess.run([str(a) for a in args], **kw)
    if kw.get("check") and r.returncode:
        raise SystemExit(f"FAILED ({r.returncode}): {' '.join(map(str, args))}")
    return r


def capture(*args):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=tool_env()).stdout


def parse_def(path):
    """{symbol: ordinal} from a genuine Symbian .def (GCC-mangled or MSVC)."""
    out = {}
    for line in path.read_text(errors="replace").splitlines():
        line = line.split(";", 1)[0].strip()
        if not line or line.upper().startswith(("EXPORTS", "IMPORTS", "NAME")):
            continue
        m = re.match(r"(\S+)\s+@\s+(\d+)\s*(\w+)?", line)
        if not m:
            raise SystemExit(f"{path}: cannot parse export line {line!r}")
        out[m.group(1)] = int(m.group(2))
    return out


def compile_one(src, dst, cc="gcc"):
    dst.parent.mkdir(parents=True, exist_ok=True)
    run(cc, *CFLAGS, *[f"-D{d}" for d in CDEFS],
        *[f"-include{p}" for p in PREINCLUDE],
        *[f"-I{p}" for p in INCS], "-c", src, "-o", dst, check=True)


def compile_asm(src, dst):
    """Assemble a .S file: no preinclude (gcc.h is C, not assembly)."""
    run("gcc", "-m32", "-c", src, "-o", dst, check=True)


def undefined(elf):
    out = capture("nm", "-u", elf)
    return sorted({ln.split()[-1] for ln in out.splitlines() if ln.strip()})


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
    """Split the genuine objects' undefined symbols into per-provider imports."""
    imports = {key: [] for key in defs}
    runtime, ambiguous, unknown = [], [], []
    for sym in undefined(elf):
        owners = [key for key in defs if sym in defs[key]]
        if len(owners) > 1:
            if sym not in AMBIGUOUS:
                ambiguous.append((sym, owners))
                continue
            owners = [AMBIGUOUS[sym]]
        if not owners:
            (runtime if sym in RUNTIME_SYMBOLS else unknown).append(sym)
            continue
        key = owners[0]
        imports[key].append((sym, defs[key][sym]))
    return imports, runtime, ambiguous, unknown


def stamp_header(path):
    """Stamp the MMP's UIDs/SID and refresh the UID checksum + header CRC.

    genuine/pack_multi.py writes uid2=0x1000008c (its EFILE default) and an
    all-zero SID, and genuine_build.patch_exports() only refreshes the checksum
    for the uid1 it flips, so elocal.mmp's `UID 0 0x100000d6`, `VENDORID` and
    `CAPABILITY` set are applied here, last.
    """
    blob = bytearray(path.read_bytes())
    vendor, caps = mmp_metadata()
    struct.pack_into("<4I", blob, 0, UID1, UID2, UID3,
                     uid_checksum(UID1, UID2, UID3))
    struct.pack_into("<3I", blob, 128, UID3, vendor, caps)
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))
    path.write_bytes(blob)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="delete obj/ first")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile + classify imports; do not link or pack")
    args = ap.parse_args()
    if args.rebuild and OBJ.exists():
        shutil.rmtree(OBJ)
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    # -- compile elocal.mmp's exact sfat SOURCE list ---------------------------
    missing = [f for f in SOURCES if not (FS / "sfat" / f).is_file()]
    if missing:
        raise SystemExit(f"genuine source missing from sfat/: {missing}")
    objs = []
    for name in SOURCES:
        o = OBJ / (Path(name).stem + ".o")
        compile_one(str(FS / "sfat" / name), o)
        objs.append(o)
    print(f"compiled {len(objs)} objects from {FS / 'sfat'}", flush=True)

    # -- port glue: the C++ allocation operators the FSY needs a definition for
    glue, start = OBJ / "port_glue.o", OBJ / "start.o"
    compile_one(str(HERE / "port_glue.cpp"), glue, "g++")
    compile_asm(str(HERE / "start.S"), start)
    objs += [glue, start]
    libgcc = capture("gcc", "-m32", "-print-libgcc-file-name").strip()

    # -- pass 1: classify every undefined symbol against the genuine defs ------
    # The glue is linked here too, so the EUSER calls it makes (User::Alloc /
    # User::Free) are classified and bound like any other genuine import.
    defs = {key: parse_def(path) for key, path in PROVIDERS}
    p1 = OBJ / "pass1.elf"
    run("ld", "-m", "elf_i386", "--emit-relocs", "-T", LINK_SCRIPT,
        "--unresolved-symbols=ignore-all", "-o", p1, *objs, check=True)
    imports, runtime, ambiguous, unknown = classify(p1, defs)

    for key in defs:
        print(f"   {key}: {len(imports[key])} imports", flush=True)
    print(f"   runtime (port glue/libgcc): {len(runtime)} "
          f"{sorted(runtime)}", flush=True)
    if ambiguous:
        raise SystemExit("ambiguous imports (in several defs; decide in "
                         f"AMBIGUOUS): {ambiguous}")
    if unknown:
        raise SystemExit("no genuine .def exports these symbols, so they would "
                         f"have to be stubbed: {unknown}")

    (OBJ / "imports.json").write_text(json.dumps(
        {key: [{"symbol": s, "ordinal": o} for s, o in v]
         for key, v in imports.items() if v}, indent=2) + "\n")
    (OBJ / "runtime_symbols.json").write_text(json.dumps(
        {s: RUNTIME_SYMBOLS[s] for s in runtime}, indent=2) + "\n")
    if args.compile_only:
        return

    # -- import thunks, export pad --------------------------------------------
    thunks_s = OBJ / "thunks.S"
    with thunks_s.open("w") as f:
        f.write(f"/* generated by build_elocal_fsy.py: PE2 import thunks for "
                f"{TARGET_NAME}.\n   One jmp per genuine .def import, through "
                f"its absolute IAT slot. */\n.section .text\n")
        for key in defs:
            for sym, _ in imports[key]:
                f.write(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                        f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
        f.write('.section .note.GNU-stack,"",@progbits\n')

    pad_s = OBJ / "export_pad.s"
    pad_s.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                     '.global _genuine_export_base\n_genuine_export_base:\n'
                     f'.space {4 * len(EXPORTS)}\n')
    compile_asm(str(thunks_s), str(OBJ / "thunks.o"))
    compile_asm(str(pad_s), str(OBJ / "export_pad.o"))

    # -- final link: code below the IAT, then PE2 pack -------------------------
    elf = OUT / f"{TARGET_NAME}.elf"
    link_objs = objs + [OBJ / "thunks.o", OBJ / "export_pad.o"]
    iat = IAT_START
    for _ in range(4):
        cmd = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", LINK_SCRIPT, "-o", elf]
        slot = 0
        for key in defs:
            for sym, _ in imports[key]:
                cmd.append(f"--defsym={sym}_slot={CODE_BASE + iat + 4 * slot:#x}")
                slot += 1
        run(*cmd, *map(str, link_objs), libgcc, check=True)
        if text_size(elf) <= iat:
            break
        iat = (text_size(elf) + 0xFFF) & ~0xFFF
    else:
        raise SystemExit(f"{TARGET_NAME}: code does not fit below the IAT")

    leftovers = undefined(elf)
    if leftovers:
        raise SystemExit(f"{TARGET_NAME}: unresolved after link: {leftovers}")
    print(f"   linked {TARGET_NAME}.elf: .text={text_size(elf):#x}, IAT={iat:#x}, "
          f"{sum(len(v) for v in imports.values())} import slots", flush=True)

    # -- export directory: .def name -> real GCC symbol -----------------------
    symbols = gb.elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, sym in EXPORTS:
        if sym not in symbols or not symbols[sym][0]:
            raise SystemExit(f"{TARGET_NAME}: export ordinal {ordinal} ({sym}) has "
                             "no symbol in the linked ELF")
        target = symbols[sym][0] - CODE_BASE
        if not 0 <= target < iat:
            raise SystemExit(f"{TARGET_NAME}: export {sym} outside .text")
        targets.append(target)
    pad_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if not 0 <= pad_off < iat:
        raise SystemExit(f"{TARGET_NAME}: export pad outside .text")

    ordinal_blocks = [(key, [o for _, o in imports[key]]) for key in defs
                      if imports[key]]
    out = pack_multi(elf.read_bytes(), ordinal_blocks, iat, UID3)
    IMAGE.write_bytes(out)
    gb.patch_exports(IMAGE, pad_off, targets, make_dll=True)
    stamp_header(IMAGE)

    run(sys.executable, TOOLS / "e32read.py", IMAGE, "--quiet", check=True)
    blob = IMAGE.read_bytes()
    uid1, uid2, uid3, chk = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    print(f"OK: {IMAGE} ({IMAGE.stat().st_size} B, "
          f"uids={uid1:#x}/{uid2:#x}/{uid3:#x} chk={chk:#x} flags={flags:#x}, "
          f"{len(ordinal_blocks)} import blocks, "
          f"{sum(len(v) for v in imports.values())} slots, "
          f"{len(targets)} export), e32read PASS", flush=True)
    print(f"   sha256 {hashlib.sha256(blob).hexdigest()}", flush=True)


if __name__ == "__main__":
    main()
