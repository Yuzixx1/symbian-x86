#!/usr/bin/env python3
"""Narrow build-contract test for ELOCAL.FSY (genuine FAT16 file system).

Checks the built image against the genuine sources, the MMP and the genuine
EABI .def files -- every assertion is re-derived from the original artifacts,
not from what the build claims it did:

  * image identity: UID1/UID2/UID3 from sfat/elocal.mmp, UID checksum, header
    CRC (re-computed), flags (V header + PE2 imports + KImageDll), CPU x86,
    dllrefs == the MMP's provider count, tools/e32read.py accepts the image;
  * exports: exactly ordinal 1 == CreateFileSystem (sl_main.cpp's only
    EXPORT_C), its directory target equals the linked ELF address of the
    genuine symbol, and the symbol is the one compiled from sfat/sl_main.cpp;
  * imports: one PE2 block per genuine .def, every IAT word equals that
    symbol's ordinal in that .def (freshly parsed), the slot counts add up to
    the IAT length, and the provider names are the ones variant/e32load.cpp
    resolves; and no import equals an export;
  * fail-closed: nothing was stubbed -- the only symbols not served by a
    genuine .def are the libgcc 64-bit division helpers, and the linked ELF has
    no undefined symbol left.

Usage: python3 genuine/fsy/tests/test_build_contract.py [--no-build]
Exit 0 = PASS.
"""
import argparse
import importlib.util
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FSY = HERE.parent
PORT = FSY.parent.parent
GEN = PORT / "genuine"
REPO = PORT.parent
KH = REPO / "kernelhwsrv"
FS = KH / "userlibandfileserver" / "fileserver"
TOOLS = PORT / "tools"
IMAGE = FSY / "build" / "ELOCAL.FSY"
ELF = FSY / "build" / "ELOCAL.FSY.elf"
OBJ = FSY / "obj"
GEN_BUILD = GEN / "build"

sys.path.insert(0, str(TOOLS))
from mke32 import (crc32_symbian, uid_checksum, KImageCrcInitialiser,  # noqa: E402
                   ECpuX86)
from elf2e32 import pe2_dll_name                                      # noqa: E402

failures = []


def check(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what, flush=True)
    if not cond:
        failures.append(what)
    return cond


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def nm(elf, *flags):
    """[(address, type, name)] for the defined symbols of an ELF."""
    out = subprocess.run(["nm", *flags, str(elf)], capture_output=True, text=True)
    rows = []
    for line in out.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] in "Tt":
            rows.append((int(parts[0], 16), parts[1], parts[2]))
    return rows


def mmp_sources():
    """sfat/elocal.mmp's non-WINS SOURCE list + USERINCLUDE set."""
    text = (FS / "sfat" / "elocal.mmp").read_text(errors="replace")
    sources, includes, wins = [], [], False
    for raw in text.splitlines():
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        token = line.split()
        if token[0].upper() == "#IF" and "WINS" in line.upper():
            wins = True
        elif token[0].upper() == "#ELSE":
            wins = False
        elif token[0].upper() == "SOURCE" and not wins:
            sources.extend(t for t in token[1:] if t.endswith(".cpp"))
        elif token[0].upper() == "USERINCLUDE" and not wins:
            includes.extend(token[1:])
    return sources, includes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-build", action="store_true",
                    help="test the existing image instead of rebuilding")
    args = ap.parse_args()
    if not args.no_build:
        check(subprocess.run([sys.executable, str(FSY / "build_elocal_fsy.py")],
                             cwd=str(PORT)).returncode == 0,
              "build_elocal_fsy.py builds the image")

    build = load("build_elocal_fsy", FSY / "build_elocal_fsy.py")
    check(IMAGE.is_file(), f"{IMAGE.relative_to(PORT)} exists")
    if failures:
        return 1
    blob = IMAGE.read_bytes()
    size = len(blob)

    # -- image identity --------------------------------------------------------
    check(subprocess.run([sys.executable, str(TOOLS / "e32read.py"),
                          str(IMAGE), "--quiet"]).returncode == 0,
          "tools/e32read.py accepts the image")
    uid1, uid2, uid3, uid_chk = struct.unpack_from("<4I", blob, 0)
    hdr_crc, = struct.unpack_from("<I", blob, 20)
    flags, = struct.unpack_from("<I", blob, 44)
    code_size, data_size, _, _, _, bss_size = struct.unpack_from("<6i", blob, 48)
    entry, code_base, data_base = struct.unpack_from("<3I", blob, 72)
    dll_refs, = struct.unpack_from("<i", blob, 84)
    exp_off, exp_count, text_size = struct.unpack_from("<3i", blob, 88)
    code_off, data_off, imp_off = struct.unpack_from("<3I", blob, 100)
    priority, cpu = struct.unpack_from("<2H", blob, 120)

    check(uid1 == 0x10000079 and uid2 == 0 and uid3 == 0x100000D6,
          f"UIDs are the MMP's: uid1={uid1:#x} uid2={uid2:#x} uid3={uid3:#x} "
          "(elocal.mmp: UID 0 0x100000d6, TARGETTYPE fsy)")
    check(uid_checksum(uid1, uid2, uid3) == uid_chk, "UID checksum recomputes")
    sid = struct.unpack_from("<3I", blob, 128)
    vendor, caps = build.mmp_metadata()
    check(sid == (uid3, vendor, caps),
          f"SID is elocal.mmp's: secure id=uid3 {sid[0]:#x}, "
          f"VendorId={sid[1]:#x}, capabilities={sid[2]:#x} "
          "(VENDORID + f32caps.mmh, bits from e32capability.h)")
    tmp = bytearray(blob[:code_off])
    struct.pack_into("<I", tmp, 20, KImageCrcInitialiser)
    check(crc32_symbian(bytes(tmp), 0) == hdr_crc, "header CRC recomputes")
    check(flags == 0x02000000 | 0x20000000 | 0x00000001,
          f"flags={flags:#x} == V header + PE2 imports + KImageDll")
    check(cpu == ECpuX86, f"cpu={cpu:#x} is x86")
    check((code_base, data_base) == (0x00400000, 0x00500000),
          "code/data bases unchanged")
    check(dll_refs == len(build.PROVIDERS),
          f"dllrefs={dll_refs} == the {len(build.PROVIDERS)} genuine LIBRARY "
          "providers of elocal.mmp")
    check(entry < code_size and blob[code_off + entry] == 0x31,
          "entry is the port DLL start stub (xor eax,eax; ret) inside code")
    check(bss_size >= 0 and data_size >= 0, "sizes are not negative")

    # -- exports ---------------------------------------------------------------
    check(exp_count == len(build.EXPORTS) == 1,
          f"export table is exactly {len(build.EXPORTS)} positional ordinal")
    target, = struct.unpack_from("<I", blob, exp_off)
    check(code_off <= exp_off and exp_off + 4 * exp_count <= code_off + code_size,
          "export directory lies inside the code region")
    defined = {name: addr for addr, _, name in nm(ELF)}
    check("CreateFileSystem" in defined,
          "the linked ELF defines the genuine export symbol CreateFileSystem")
    check(target == defined.get("CreateFileSystem", -1) - code_base,
          f"ordinal 1 target code+{target:#x} == ELF address of "
          "CreateFileSystem")
    sl_main = (FS / "sfat" / "sl_main.cpp").read_text(errors="replace")
    check('EXPORT_C CFileSystem* CreateFileSystem()' in sl_main,
          "sfat/sl_main.cpp still declares the FSY entry as "
          "EXPORT_C CFileSystem* CreateFileSystem()")
    check("_ZN14CFatFileSystem3NewEv" in defined,
          "the image links the genuine CFatFileSystem::New it returns")
    stub = blob[code_off + target:code_off + target + 3]
    check(stub not in (b"\x31\xc0\xc3", b"\xc3\x00\x00"),
          f"ordinal 1 body starts {stub.hex()} -- not a ret-0 placeholder")

    # -- imports ---------------------------------------------------------------
    section = blob[imp_off:]
    sec_size, = struct.unpack_from("<i", section, 0)
    check(sec_size + 4 <= len(section), "import section size fits the file")
    blocks = [struct.unpack_from("<2i", section, 4 + 8 * i) for i in range(dll_refs)]
    names = []
    for name_off, count in blocks:
        end = section.index(b"\0", name_off)
        names.append((section[name_off:end].decode(), count))
    recorded = json.loads((OBJ / "imports.json").read_text())
    defs = {key: build.parse_def(path) for key, path in build.PROVIDERS}
    keys = [k for k, _ in build.PROVIDERS if recorded.get(k)]
    check([n for n, _ in names] ==
          [pe2_dll_name(k).rstrip(b"\0").decode() for k in keys],
          f"import blocks name the genuine providers in IAT order: "
          f"{[n for n, _ in names]}")
    slots = sum(count for _, count in names)
    check(slots == sum(len(recorded[k]) for k in keys),
          f"{slots} IAT slots == the {sum(len(recorded[k]) for k in keys)} "
          "classified genuine imports")
    check(text_size + 4 * slots <= code_size, "the IAT fits inside the code region")
    iat = [struct.unpack_from("<I", blob, code_off + text_size + 4 * k)[0]
           for k in range(slots)]

    bad, slot = [], 0
    for key, count in zip(keys, [c for _, c in names]):
        for entry in recorded[key]:
            if entry["ordinal"] != iat[slot] or \
                    defs[key].get(entry["symbol"]) != iat[slot] or \
                    defs[key].get(entry["symbol"]) is None:
                bad.append((key, entry["symbol"], iat[slot]))
            slot += 1
    check(not bad, f"every IAT word equals its symbol's freshly parsed genuine "
                   f".def ordinal ({slots} slots, {len(bad)} mismatches)")
    for row in bad[:8]:
        print(f"    provider {row[0]} symbol {row[1]} IAT {row[2]}")
    exports = {"CreateFileSystem"}
    both = [e["symbol"] for v in recorded.values() for e in v if e["symbol"] in exports]
    check(not both, f"no symbol is both imported and exported ({both})")

    # -- can the providers actually serve these ordinals? ----------------------
    # variant/e32load.cpp rejects a slot whose ordinal exceeds the resident
    # image's export count, so each block is checked against the image the port
    # stages today.  'efile' is the documented blocker: !FileServer is an EXE
    # with no export table yet, which is another agent's fix, not a stub here.
    resident = {"euser": PORT / "EUSER.DLL",
                "efile": GEN_BUILD / "EFILE.E32",
                "hal": GEN_BUILD / "HAL.DLL",
                "efsrv": GEN_BUILD / "EFSRV.DLL"}
    unserved = []
    for key in keys:
        image = resident[key]
        if not image.is_file():
            unserved.append(key)
            print(f"NOTE  provider {key}: {image.name} is not built here")
            continue
        host = image.read_bytes()
        count, = struct.unpack_from("<i", host, 92)
        top = max(e["ordinal"] for e in recorded[key])
        if count >= top:
            check(True, f"provider {key}: {image.name} exports {count} ordinals, "
                        f"covers the highest slot ({top})")
        else:
            unserved.append(key)
            print(f"NOTE  provider {key}: {len(recorded[key])} slots up to ordinal "
                  f"{top}, but {image.name} exports {count} -- an ordinal the "
                  "loader will reject")
    check(set(unserved) <= {"efile"},
          f"only the !FileServer block is unserved today ({sorted(unserved)}); "
          "euser/hal/efsrv cover their ordinals")

    # -- fail-closed -----------------------------------------------------------
    runtime = json.loads((OBJ / "runtime_symbols.json").read_text())
    check(set(runtime) <= set(build.RUNTIME_SYMBOLS),
          f"only libgcc helpers bypass the genuine .def imports: {sorted(runtime)}")
    check(not (OBJ / "stubs.S").exists(),
          "the build generated no ret-0 stub object (unlike genuine/efat32)")
    left = subprocess.run(["nm", "-u", str(ELF)], capture_output=True, text=True).stdout
    check(not left.strip(), f"the linked ELF has no undefined symbol ({left.strip()[:120]})")

    # -- source fidelity -------------------------------------------------------
    sources, includes = mmp_sources()
    check(sources == build.SOURCES,
          f"compiled sources are exactly elocal.mmp's {len(sources)} SOURCE "
          "files, in MMP order")
    want_incs = {(FS / i.replace("../", "")).resolve() for i in includes}
    got_incs = {Path(i).resolve() for i in build.INCS}
    check(want_incs <= got_incs,
          f"the build's include path covers the MMP's USERINCLUDE set "
          f"{sorted(i.name for i in want_incs)}")
    check(not [i for i in build.INCS if "sfat32" in i or "swins" in i],
          "neither the FAT32 nor the WINS include tree is on the path")
    check("swins/elocal.cpp" not in " ".join(str(p) for p in OBJ.iterdir()),
          "the WINS emulator source (swins/elocal.cpp) was not compiled")
    check(not (OBJ / "elocal.o").exists(),
          "no object from the WINS branch is in the image")

    print()
    if failures:
        print(f"FAIL: {len(failures)} assertion(s) failed")
        return 1
    print(f"PASS: ELOCAL.FSY {size} bytes, {len(names)} providers, {slots} import "
          f"slots, 1 export, uids {uid1:#x}/{uid2:#x}/{uid3:#x}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
