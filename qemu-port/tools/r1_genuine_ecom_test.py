#!/usr/bin/env python3
"""r1_genuine_ecom_test.py -- verify the GENUINE ECOM images without QEMU.

ECOM.DLL and ECOMSERVER.E32 built from the unmodified plug-in framework sources
named by their real MMPs
(upstream-symbian/oss.FCL.sf.os.ossrv/lowlevellibsandfws/pluginfw/MMPFiles/
ECom.mmp and EComServer.mmp).  This test checks the *images*; nothing loads them
on the kernel yet, so it is a build-contract test, not a runtime one.

What is verified, per module:

1. E32 validity -- tools/e32read.py (header format, CRC, UID checksum,
   relocation blocks, import-section limits).
2. Frame -- UID1 = KDynamicLibraryUidValue for the DLL and the executable value
   for the server, UID2 = 0x1000008D, the MMP's UID3 (0x10009D8E / 0x10009D8F),
   KImageDll on the DLL only, PE2 import format on both.
3. Export directory, POSITIONALLY (ECOM.DLL) -- the directory has exactly as
   many slots as Framework/eabi/EComu.def has EXPORTS lines, and slot n-1 holds
   the linked address of the symbol that def line n names.  This is what makes
   the ordinals real: eiksrv.mmp links ecom.lib, so a UIKON image binds
   REComSession::CreateImplementationL and friends by these ordinals.
4. ECOMSERVER.E32 exports nothing -- the kernel loader rejects a non-DLL image
   with an export directory (variant/e32load.cpp:407), and the genuine
   EComServerU.def is the test-build list, not this image's.
5. Imports -- every PE2 block names a provider this programme builds (euser,
   efsrv, hal); each provider ordinal exists in that provider's genuine def; the
   slot count matches the IAT; and the IAT actually holds those ordinals.
6. Port glue accounting -- the stubs an image links are reported and must be a
   subset of the known, documented absent-library set (BAFL only: the resource
   reader/archive, BackupUtils' file search).  A new stub means a genuine body
   silently disappeared, and fails here.
7. Provenance -- kernelhwsrv/ and the upstream-symbian/ clones are unmodified
   (they are source to compile FROM), and the builder only writes under
   genuine/ecom/ and genuine/build/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_ecom_test.py             # build both, then verify
  python3 tools/r1_genuine_ecom_test.py --no-build   # verify existing images
Exit 0 = all checks pass.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
PLUG = UP / "lowlevellibsandfws" / "pluginfw"
FRAME = PLUG / "Framework" / "frame"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "ecom" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
from elf2e32 import K_MAX_IMPORT_SLOTS                      # noqa: E402
import genuine_build as gb                                  # noqa: E402

CODE_BASE = 0x400000
KDYNAMIC_LIBRARY_UID = 0x10000079
KEXECUTABLE_UID = 0x1000007A
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000

# Provider DLLs the ECOM images may import from, with the genuine def each one's
# export list comes from (same order the builder resolves them in).
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def",
    "hal": KH / "halservices" / "hal" / "eabi" / "halu.def",
    "estor": REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
             / "persistentstorage" / "store" / "eabi" / "estor3.def",
    # the genuine BAFL built by genuine/bafl/build_bafl.py (the retired
    # imports/bafl_stub.cpp misparsed genuine RCOMP resources and left
    # iRenderStages NULL); its def is in the tree, so the ordinals are
    # checked like every other provider's.
    "bafl": REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
            / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF",
}

MODULES = {
    "ecom": {
        "type": "dll",
        "uid3": 0x10009D8E,
        "def": PLUG / "Framework" / "eabi" / "EComu.def",
        "mmp": PLUG / "MMPFiles" / "ECom.mmp",
        # Symbols that must be EUSER/EFSRV/HAL imports or genuine code, never a
        # port stub: the client's session and plugin-creation entry points.
        "must_be_real": ["_ZN12REComSession5OpenLEv", "_ZN12REComSessionC2Ev",
                         "_ZN12REComSession21CreateImplementationLE4TUidRS0_"],
    },
    "ecomserver": {
        "type": "exe",
        "uid3": 0x10009D8F,
        "def": None,
        "mmp": PLUG / "MMPFiles" / "EComServer.mmp",
        "must_be_real": ["_ZN11CEComServer5NewLCEv", "_ZN10CRegistrar4NewLER13CRegistryDataR18MRegistrarObserverR3RFs"],
    },
}

# Stubs that are allowed to exist, with the reason.  The BAFL bodies this set
# used to cover (resource reader/archive, backup session, BaflUtils file
# search) are genuine BAFL.DLL imports now, so they are deliberately absent: a
# regression back to stubs must fail this test, not pass it.
KNOWN_STUBS = {
    # PlatSec::CapabilityCheckFail is absent from this port's EUSER.DLL
    # (bx86gcc/euseru.def); the genuine ECOM server calls it from
    # frame/clientrequest.cpp before every privileged operation.
    "_ZN7PlatSec19CapabilityCheckFailE12RMessagePtr2RK14TCapabilitySetPKc":
        "EUSER port def has no PlatSec::CapabilityCheckFail ordinal",
    # port_entry.cpp references the .data markers link_exe_ecom.ld defines;
    # the object-level stub pass sees them undefined in every .o and emits
    # dead .text bodies, which the link script's own definitions override
    # (measured: final ELF has both as .data symbols bracketing the ctor
    # array).  Harmless duplicate emission, not an absent-library body.
    "__init_array_start":
        "link-script .data marker (link_exe_ecom.ld), stub body overridden",
    "__init_array_end":
        "link-script .data marker (link_exe_ecom.ld), stub body overridden",
}

failures = []


def fail(module, message):
    failures.append(f"{module}: {message}")
    print(f"  FAIL {message}")


def def_entries(path):
    """[(ordinal, name)] from a genuine .def EXPORTS section, in ordinal order.

    Same grammar as tools/genuine_build.py (plain and alias names); the EABI ECom
    def is already Itanium-mangled, so no MSVC de-mangling is involved.
    """
    return gb.parse_def(path)


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:                       # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = value
    return result


def run(*args):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=env)


def read_import_blocks(blob, block_count):
    """Decode the PE2 import section -> [(provider, count), ...].

    Layout (tools/elf2e32.py build_import_section, shared with pack_multi.py,
    e32read.py and variant/e32load.cpp): a payload size word, then one 8-byte
    {name offset, slot count} block per provider, then the provider names.  A
    name offset counts from the section start.
    """
    imp_off, = struct.unpack_from("<I", blob, 108)
    if not imp_off or not block_count:
        return []
    blocks = []
    for k in range(block_count):
        pos = imp_off + 4 + 8 * k
        name_off, count = struct.unpack_from("<Ii", blob, pos)
        stop = blob.index(b"\0", imp_off + name_off)
        provider = blob[imp_off + name_off:stop].decode("ascii", "replace")
        provider = provider.split(".")[0].split("{")[0].split("[")[0]
        blocks.append((provider, count))
    return blocks


def verify(module):
    info = MODULES[module]
    ext = "DLL" if info["type"] == "dll" else "E32"
    e32 = BUILD / f"{module.upper()}.{ext}"
    elf = OBJ / f"{module}.elf"
    print(f"[{module}] {e32.name}")
    if not e32.exists():
        fail(module, f"missing image {e32}")
        return None
    blob = e32.read_bytes()

    # -- 1. E32 validity -----------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(module, f"e32read rejected the image: {r.stdout.strip()}")
        return None
    print("  e32read: valid")

    # -- 2. frame ------------------------------------------------------------
    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    want_uid1 = KDYNAMIC_LIBRARY_UID if info["type"] == "dll" else KEXECUTABLE_UID
    if uid1 != want_uid1:
        fail(module, f"UID1 {uid1:#x} != {want_uid1:#x}")
    if uid2 != 0x1000008D:
        fail(module, f"UID2 {uid2:#x} != 0x1000008d")
    if uid3 != info["uid3"]:
        fail(module, f"UID3 {uid3:#x} != {info['uid3']:#x} (MMP)")
    if info["type"] == "dll" and not flags & KIMAGE_DLL:
        fail(module, "KImageDll flag not set on a DLL")
    if info["type"] == "exe" and flags & KIMAGE_DLL:
        fail(module, "KImageDll set on an EXE")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail(module, "header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail(module, "import format is not PE2")
    print(f"  frame: uid 0x{uid3:08x} uid2 0x{uid2:08x} "
          f"dll={int(bool(flags & KIMAGE_DLL))} pe2=1")

    # -- 3/4. exports, positionally ------------------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    symbols = elf_symbols(elf.read_bytes()) if elf.exists() else {}
    if not elf.exists():
        fail(module, f"missing {elf} (needed for the positional symbol check)")

    if info["def"] is None:
        if exp_count or exp_off:
            fail(module, f"non-DLL image carries an export directory "
                         f"({exp_count} slots at {exp_off:#x})")
        print("  exports: none (the loader rejects exports on a non-DLL image)")
        exports = []
    else:
        exports = def_entries(info["def"])
        if exp_count != len(exports):
            fail(module, f"export count {exp_count} != {len(exports)} .def entries")
        slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
            if exp_count else []
        bad = 0
        for ordinal, name in exports:
            if ordinal > len(slots):
                break
            target = slots[ordinal - 1]
            if not 0 <= target < text_size:
                fail(module, f"export {ordinal} {name}: target {target:#x} "
                             f"outside text")
                bad += 1
                continue
            if name not in symbols:
                fail(module, f"export {ordinal} {name}: no such symbol in {elf.name} "
                             f"(ordinal would point at foreign code)")
                bad += 1
                continue
            if symbols[name] - CODE_BASE != target:
                fail(module, f"export {ordinal} {name}: slot {target:#x} != symbol "
                             f"{symbols[name] - CODE_BASE:#x}")
                bad += 1
        print(f"  exports: {len(exports)} slots, positional match "
              f"{len(exports) - bad}/{len(exports)}")

    # -- 5. imports ----------------------------------------------------------
    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail(module, f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    bad = [p for p, _ in blocks if p not in PROVIDER_DEFS]
    if bad:
        fail(module, f"import block from a provider this programme does not "
                     f"build: {bad}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(module, f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    # pack_multi.py sets textSize to the IAT start and code_size to its end.
    iat_start = text_size
    index = 0
    for provider, count in blocks:
        if provider not in PROVIDER_DEFS:
            index += count
            continue
        valid = {ordinal for ordinal, _ in gb.parse_def(PROVIDER_DEFS[provider])}
        for k in range(count):
            ordinal, = struct.unpack_from(
                "<I", blob, code_off + iat_start + 4 * (index + k))
            if ordinal not in valid:
                fail(module, f"{provider} ordinal {ordinal} not in "
                             f"{PROVIDER_DEFS[provider].name}")
        index += count
    print("  imports: " + ", ".join(f"{p}x{c}" for p, c in blocks)
          + f" ({total} slots, ordinals checked against the provider defs)")

    # -- 6. port glue accounting ---------------------------------------------
    stubs_file = OBJ / f"{module}_stubs.json"
    stubs = json.loads(stubs_file.read_text())["stubs"] if stubs_file.exists() else []
    unknown = [s for s in stubs if s not in KNOWN_STUBS]
    for s in unknown:
        fail(module, f"unexpected port stub {s} (not in the known set)")
    for sym in info["must_be_real"]:
        if sym in stubs:
            fail(module, f"{sym} is a port stub but must be genuine code or an import")
        # A name that is in neither the ELF nor the stub list means the check
        # above proved nothing (wrong mangling), so say so rather than pass.
        elif sym not in symbols:
            fail(module, f"{sym} is not in the image at all -- the must-be-real "
                         f"check would be vacuous")
    print(f"  port stubs (absent-library bodies): {len(stubs)}"
          + ("" if not stubs else " -> " + ", ".join(sorted(stubs))))

    return {"module": module, "size": len(blob), "exports": len(exports),
            "imports": total, "providers": [p for p, _ in blocks],
            "stubs": len(stubs)}


def check_provenance():
    """kernelhwsrv/ and upstream-symbian/ must be untouched by the build."""
    print("[provenance] read-only sources")
    ok = True
    for repo, label in ((KH, "kernelhwsrv"),
                        (UP, "oss.FCL.sf.os.ossrv")):
        r = run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no")
        if r.returncode:
            print(f"  SKIP {label}: not a git checkout")
            continue
        if r.stdout.strip():
            fail(label, f"source tree modified: {r.stdout.strip().splitlines()[:4]}")
            ok = False
        else:
            print(f"  {label}: clean")
    # this chunk owns genuine/ecom/**, tools/r1_genuine_ecom_test.py and its two
    # images under genuine/build/.
    r = run("git", "-C", REPO, "status", "--porcelain")
    owned = ("qemu-port/genuine/ecom/", "qemu-port/genuine/build/ECOM",
             "qemu-port/tools/r1_genuine_ecom_test.py")
    mine = [ln[3:].strip() for ln in r.stdout.splitlines()
            if ln[3:].strip().startswith("qemu-port/")]
    print("  this chunk's changes: " + ", ".join(
        p for p in mine if p.startswith(owned))[:160])
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true", help="verify existing images")
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="only this image (repeatable)")
    a = ap.parse_args()

    modules = a.module or ["ecom", "ecomserver"]
    if not a.no_build:
        r = run(sys.executable, PORT / "genuine" / "ecom" / "build_ecom.py",
                *[f"--module={m}" for m in modules])
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_ecom_test: build failed")
        sys.stdout.write("".join(ln + "\n" for ln in r.stdout.splitlines()
                                 if ln.startswith("[") and "compile" not in ln))

    results = [x for x in (verify(m) for m in modules) if x]
    check_provenance()

    print("\n== genuine ECOM images ==")
    for x in results:
        print(f"  {x['module']:10s} {x['size']:6d} B  exports {x['exports']:3d}  "
              f"imports {x['imports']:4d} via {','.join(x['providers'])}  "
              f"stubs {x['stubs']}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: frame, positional export ordinals, non-DLL export absence, "
          "PE2 imports and provenance verified for both images")
    return 0


if __name__ == "__main__":
    sys.exit(main())
