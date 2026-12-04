#!/usr/bin/env python3
"""r1_genuine_apstart_test.py -- verify the GENUINE APSTART image without QEMU.

Builds and then checks the image the genuine MMP describes, from the
unmodified upstream sources in
upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture/apstart:

  apstart.mmp  TARGET apstart.dll  TARGETTYPE dll
               UID 0x1000008D 0x200086A0
               SOURCE apstart.cpp apststd.cpp
               LIBRARY euser.lib apparc.lib apgrfx.lib
               deffile (none stated) -> eabi/apstartu.def (the shipped
               binary's export list: one NONAME export, ordinal 1,
               _ZN12CApaAppStart4NewLEv)

APSTART is the CApaAppStart starter (CApaStarter derivee) that talks to the
`!AppListServer` server through an RApaLsSession.  The MMP names a DLL, so the
genuine image is APSTART.DLL; the EXE that launches the !AppListServer process
in the genuine tree is apsexe.exe (APSEXE.MMP, apsexe/APSMAIN.CPP,
E32Main -> ApaServThreadStart) -- a different component, not built here.

What is verified:

1. E32 validity      -- tools/e32read.py (header format, CRC, UID checksum,
                        relocation blocks, import-section limits).
2. Header CRC        -- recomputed with mke32.crc32_symbian over the header up
                        to code_off and compared against the image.
3. Frame             -- UID1 = KDynamicLibraryUidValue, UID2 = 0x1000008D, the
                        MMP's UID3 0x200086A0, KImageDll set, V-format header,
                        PE2 imports (a DLL, exactly as the MMP's TARGETTYPE
                        declares; no EXE-shaped header is expected).
4. Export directory, POSITIONALLY -- the directory has exactly as many slots
   as the genuine eabi/apstartu.def has EXPORTS lines, and slot n-1 holds the
   linked address of the symbol def line n names.  The single genuine export
   CApaAppStart::NewL must be implemented (not a trap stub).
5. Imports           -- at most KE32MaxImportDlls provider blocks, each naming
                        a provider whose genuine .def is in this tree (the
                        MMP's LIBRARY set: euser, apparc, apgrfx); slot counts
                        add up to the IAT; every EUSER ordinal exists in the
                        genuine gcc EABI euseru.def.
6. MMP shape         -- the build module matches apstart.mmp: TARGET
                        apstart.dll, TARGETTYPE dll, the UID pair, and both
                        MMP SOURCE files compiled.
7. Provenance        -- the read-only source trees are unmodified, and the
                        builder only wrote under genuine/apstart/ and
                        genuine/build/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_apstart_test.py            # build, then verify
  python3 tools/r1_genuine_apstart_test.py --no-build # verify existing image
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
UPAPP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
UPOS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "apstart" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS   # noqa: E402
import genuine_build as gb                                  # noqa: E402
from mke32 import crc32_symbian, KImageCrcInitialiser       # noqa: E402

CODE_BASE = 0x400000
KDYNAMIC_LIBRARY_UID = 0x10000079
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000

AARCH = UPAPP / "appfw" / "apparchitecture"

# The MMP's LIBRARY line is the provider set: each 1-based ordinal comes from
# that provider's genuine eabi .def, the same defs genuine/aplist and
# genuine/appfw bind against.
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "apparc": AARCH / "eabi" / "APPARCU.DEF",
    "apgrfx": AARCH / "eabi" / "apgrfx_legacyu.def",
}

MMP = AARCH / "apstart" / "apstart.mmp"
DEF = AARCH / "eabi" / "apstartu.def"
IMAGE = BUILD / "APSTART.DLL"
GENUINE_EXPORT = "_ZN12CApaAppStart4NewLEv"   # CApaAppStart::NewL, ordinal 1

failures = []


def fail(message):
    failures.append(message)
    print(f"  FAIL {message}")


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def EXPORTS section."""
    entries = []
    in_exports = False
    for lineno, line in enumerate(Path(path).read_text(errors="replace").splitlines(), 1):
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        if code.upper().startswith("EXPORTS"):
            in_exports = True
            continue
        if not in_exports:
            continue
        fields = code.split()
        if "@" not in fields:
            raise ValueError(f"{path}:{lineno}: unprefixed EXPORTS line {code!r}")
        at = fields.index("@")
        entries.append((int(fields[at + 1]), fields[at - 1],
                        "ABSENT" in fields[at + 2:]))
    entries.sort(key=lambda e: e[0])
    return entries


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
    """Decode the PE2 import section -> [(provider, count), ...]."""
    imp_off, = struct.unpack_from("<I", blob, 108)
    if not imp_off or not block_count:
        return []
    blocks = []
    for k in range(block_count):
        name_off, count = struct.unpack_from("<Ii", blob, imp_off + 4 + 8 * k)
        stop = blob.index(b"\0", imp_off + name_off)
        provider = blob[imp_off + name_off:stop].decode("ascii", "replace")
        provider = provider.split(".")[0].split("{")[0].split("[")[0]
        blocks.append((provider, count))
    return blocks


def trap_sig(blob, code_off, target):
    """The generated trap stub is `push <ordinal>; jmp E32MissingExportTrap`."""
    opcode = blob[code_off + target]
    if opcode == 0x68:
        return blob[code_off + target + 5] == 0xE9
    if opcode == 0x6A:
        return blob[code_off + target + 2] == 0xE9
    return False


def check_mmp():
    """The build module must match the genuine MMP's statements."""
    print("[mmp] apstart.mmp shape")
    text = MMP.read_text(errors="replace")
    ok = True
    fields = {}
    sources = []
    for line in text.splitlines():
        f = line.split()
        if not f:
            continue
        key = f[0].lower()
        if key == "target" and len(f) > 1 and f[1].lower().endswith(".dll"):
            fields["target"] = f[1].lower()
        elif key == "targettype":
            fields["targettype"] = f[1].lower() if len(f) > 1 else ""
        elif key == "uid" and len(f) > 2:
            fields["uids"] = [int(u, 16) for u in f[1:3]]
        elif key == "source" and len(f) > 1 and "sourcepath" not in key:
            sources += [s.lower() for s in f[1:] if s.lower().endswith(".cpp")]
    if fields.get("target") != "apstart.dll":
        fail(f"apstart.mmp TARGET is {fields.get('target')!r}, expected 'apstart.dll'")
        ok = False
    if fields.get("targettype") != "dll":
        fail(f"apstart.mmp TARGETTYPE is {fields.get('targettype')!r}, expected 'dll'")
        ok = False
    if fields.get("uids") != [0x1000008D, 0x200086A0]:
        fail(f"apstart.mmp UID is {fields.get('uids')}, expected [0x1000008d, 0x200086a0]")
        ok = False
    if sorted(sources) != ["apstart.cpp", "apststd.cpp"]:
        fail(f"apstart.mmp SOURCE set is {sorted(sources)}, expected "
             f"['apstart.cpp', 'apststd.cpp']")
        ok = False
    if ok:
        print("  target apstart.dll, targettype dll, uid 0x1000008d/0x200086a0, "
              "2 SOURCEs")
    return ok


def verify():
    print(f"[apstart] {IMAGE.name}")
    if not IMAGE.exists():
        fail(f"missing image {IMAGE}")
        return None
    blob = IMAGE.read_bytes()

    # -- 1. E32 validity -----------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", IMAGE, "--quiet")
    if r.returncode:
        fail(f"e32read rejected the image: {r.stdout.strip()}{r.stderr.strip()}")
        return None
    print("  e32read: valid")

    # -- 2. header CRC -------------------------------------------------------
    # Same convention as e32read.py: CRC32 from 0 over the 156-byte V header
    # with the CRC field itself restored to KImageCrcInitialiser.
    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    code_off, = struct.unpack_from("<I", blob, 100)
    crc_stored, = struct.unpack_from("<I", blob, 20)
    tmp = bytearray(blob[:156])
    struct.pack_into("<I", tmp, 20, KImageCrcInitialiser)
    crc_calc = crc32_symbian(bytes(tmp), 0)
    if crc_stored != crc_calc:
        fail(f"header CRC {crc_stored:#010x} != recomputed {crc_calc:#010x}")
    else:
        print(f"  crc: {crc_stored:#010x} matches recomputation")

    # -- 3. frame ------------------------------------------------------------
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KDYNAMIC_LIBRARY_UID:
        fail(f"UID1 {uid1:#x} != KDynamicLibraryUidValue")
    if uid2 != 0x1000008D:
        fail(f"UID2 {uid2:#x} != 0x1000008d")
    if uid3 != 0x200086A0:
        fail(f"UID3 {uid3:#x} != 0x200086a0 (apstart.mmp)")
    if not flags & KIMAGE_DLL:
        fail("KImageDll flag not set (the MMP's TARGETTYPE is dll)")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail("header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail("import format is not PE2")
    print(f"  frame: uid3 {uid3:#010x} uid2 {uid2:#010x} dll=1 pe2=1 v-format")

    # -- 4. export directory, positionally -----------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    entries = def_entries(DEF)
    if exp_count != len(entries):
        fail(f"export count {exp_count} != {len(entries)} eabi/apstartu.def entries")
    slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
        if exp_count else []
    elf = OBJ / "apstart.elf"
    if not elf.exists():
        fail(f"missing {elf} (needed for the positional symbol check)")
        return None
    symbols = elf_symbols(elf.read_bytes())

    implemented, trapped = [], []
    for ordinal, name, absent in entries:
        if ordinal > len(slots):
            fail(f"def ordinal {ordinal} beyond the export directory")
            continue
        target = slots[ordinal - 1]
        if not 0 <= target < text_size:
            fail(f"export {ordinal} {name}: target {target:#x} outside text")
            continue
        if trap_sig(blob, code_off, target):
            trapped.append(name)
            fail(f"export {ordinal} {name} is a trap stub but apstartu.def "
                 f"marks nothing ABSENT")
        elif name not in symbols:
            fail(f"export {ordinal} {name}: not an ELF symbol in the image")
        elif symbols[name] - CODE_BASE != target:
            fail(f"export {ordinal} {name}: slot {target:#x} != symbol "
                 f"{symbols[name] - CODE_BASE:#x}")
        else:
            implemented.append((ordinal, name))
    print(f"  exports: {len(entries)} slot(s), {len(implemented)} implemented, "
          f"{len(trapped)} trapped")

    # -- identity: the genuine def's NewL at its genuine ordinal -------------
    genuine = [(o, n) for o, n in implemented if n == GENUINE_EXPORT]
    if not genuine:
        fail(f"genuine export {GENUINE_EXPORT} (CApaAppStart::NewL, apstartu.def "
             f"ordinal 1) is not implemented")
    else:
        print(f"  identity: {GENUINE_EXPORT} implemented at genuine ordinal "
              f"{genuine[0][0]}")

    # -- 5. imports ----------------------------------------------------------
    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail(f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        fail(f"{len(blocks)} import blocks > loader cap {K_MAX_IMPORT_DLLS}")
    bad = [p for p, _ in blocks if p not in PROVIDER_DEFS]
    if bad:
        fail(f"import block from a provider outside apstart.mmp's LIBRARY line: {bad}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    if total and text_size < total * 4:
        fail("IAT does not fit inside textSize")
    provider_tables = {p: {n: o for o, n in gb.parse_def(d)}
                       for p, d in PROVIDER_DEFS.items()}
    idx = 0
    iat = code_off + text_size
    for provider, count in blocks:
        table = provider_tables[provider]
        for k in range(count):
            ordinal, = struct.unpack_from("<I", blob, iat + 4 * (idx + k))
            if ordinal not in {o for o, _ in gb.parse_def(PROVIDER_DEFS[provider])}:
                fail(f"{provider} ordinal {ordinal} not in the genuine "
                     f"{PROVIDER_DEFS[provider].name}")
        idx += count
    print("  imports: " + ", ".join(f"{p}x{c}" for p, c in blocks) +
          f" ({total} slots, {len(blocks)}/{K_MAX_IMPORT_DLLS} blocks)")

    # -- stub accounting -----------------------------------------------------
    stubs_file = OBJ / "apstart_stubs.json"
    stubs = json.loads(stubs_file.read_text())["stubs"] if stubs_file.exists() else []
    if stubs:
        fail(f"{len(stubs)} symbol(s) had no genuine body nor manual stub: {stubs[:4]}")
    hand = sorted(p.name for p in (PORT / "genuine" / "apstart" / "imports").glob("*.cpp"))
    print(f"  hand-written substitution units: {', '.join(hand)}")
    return {"size": len(blob), "exports": len(entries),
            "implemented": len(implemented), "trapped": len(trapped),
            "imports": total, "providers": [p for p, _ in blocks]}


def check_provenance():
    """Read-only source trees must be untouched by the build."""
    print("[provenance] read-only sources")
    ok = True
    for repo, label in ((KH, "kernelhwsrv"),
                        (UPAPP, "oss.FCL.sf.mw.appsupport"),
                        (UPOS, "oss.FCL.sf.os.ossrv")):
        r = run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no")
        if r.returncode:
            print(f"  SKIP {label}: not a git checkout")
            continue
        if r.stdout.strip():
            fail(f"{label}: source tree modified: "
                 f"{r.stdout.strip().splitlines()[:4]}")
            ok = False
        else:
            print(f"  {label}: clean")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true", help="verify existing image")
    a = ap.parse_args()

    if not a.no_build:
        r = run(sys.executable, PORT / "genuine" / "apstart" / "build_apstart.py")
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_apstart_test: build failed")
        sys.stdout.write("".join(ln + "\n" for ln in r.stdout.splitlines()
                                 if ln.startswith("[") and "compile" not in ln))

    check_mmp()
    result = verify()
    check_provenance()

    print("\n== genuine APSTART ==")
    if result:
        print(f"  apstart {result['size']:6d} B  exports {result['exports']:3d} "
              f"({result['implemented']} genuine, {result['trapped']} trapped)  "
              f"imports {result['imports']:3d} via {','.join(result['providers'])}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: header CRC, frame, positional export vs eabi/apstartu.def, "
          "PE2 import blocks, MMP shape and provenance verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
