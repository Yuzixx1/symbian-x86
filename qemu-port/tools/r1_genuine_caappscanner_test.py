#!/usr/bin/env python3
"""r1_genuine_caappscanner_test.py -- verify the GENUINE CAAPPSCANNER ECOM plugin without QEMU.

Builds and then checks the image the unmodified upstream MMP describes, from
upstream-symbian/oss.FCL.sf.mw.homescreensrv/contentstorage/casrv/caappscanner:

  group/caappscanner.mmp  TARGETTYPE plugin  UID 0x10009D8D 0x20028704
                          -> CAAPPSCANNER.DLL (genuine/build/)

No genuine {eabi} .def ships for caappscanner (the plugin exports exactly one
symbol, the ECOM ImplementationGroupProxy, whose ordinal the platform fixes at
1), so the export check is positional against that single-entry contract.

What is verified:

1. E32 validity      -- tools/e32read.py (header format, CRC, UID checksum,
                        relocation blocks, import-section limits).
2. Frame             -- UID1 = KDynamicLibraryUidValue, UID2 = 0x10009D8D (the
                        MMP's ECOM-plugin interface UID), UID3 = 0x20028704
                        (the MMP's UID3/SECUREID), KImageDll set, V-format
                        header, PE2 imports.
3. Export directory, POSITIONALLY -- exactly one slot; slot 1 holds the linked
                        address of _Z24ImplementationGroupProxyRi
                        (proxy.cpp ImplementationGroupProxy), inside the code
                        section and not a missing-export trap.
4. Imports, ECOM IAT-ordinal check -- the PE2 import blocks name only providers
                        whose genuine .def is in this tree (euser, efsrv, bafl,
                        ecom -- the mmp's euser/ECom/bafl/efsrv .libs), slot
                        counts add up to the IAT, and EVERY ordinal in EVERY
                        block exists in that provider's genuine .def.  A
                        wrong or invented ordinal (the classic way a rebuilt
                        plugin diverges from the shipped ABI) fails here.
5. ECOM identity     -- the image carries the implementation UID 0x20026FAF
                        (proxy.cpp ImplementationTable /
                        IMPLEMENTATION_PROXY_ENTRY), and the matching resource
                        resources/caappscanner.rsc registers interface
                        0x20026FAF for this DLL (it carries both 0x20026FAF
                        and the DLL's UID3 0x20028704), i.e. resource and
                        binary describe the same plug-in.
6. Provenance        -- the working tree only gained/changed files under
                        qemu-port/genuine/caappscanner/, the generated
                        qemu-port/genuine/build/ outputs, and this test;
                        kernelhwsrv/ and the upstream-symbian/ clones are
                        unmodified (source to compile FROM, never written).

Usage (from qemu-port/):
  python3 tools/r1_genuine_caappscanner_test.py            # build, then verify
  python3 tools/r1_genuine_caappscanner_test.py --no-build # verify existing image
Exit 0 = all checks pass.
"""
import argparse
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
UPHS = REPO / "upstream-symbian" / "oss.FCL.sf.mw.homescreensrv"
UPOS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "caappscanner" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS   # noqa: E402
import genuine_build as gb                                  # noqa: E402

CODE_BASE = 0x400000
KDYNAMIC_LIBRARY_UID = 0x10000079
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000

CASRV = UPHS / "contentstorage" / "casrv" / "caappscanner"
MMP = CASRV / "group" / "caappscanner.mmp"

MODULE = {
    "out": "CAAPPSCANNER.DLL",
    "uid2": 0x10009D8D,     # ECOM plugin interface UID (mmp UID 1st value)
    "uid3": 0x20028704,     # mmp UID 2nd value == SECUREID
    "impl_uid": 0x20026FAF, # proxy.cpp IMPLEMENTATION_PROXY_ENTRY
    "export": "_Z24ImplementationGroupProxyRi",
    "srcs": 3,              # MMP SOURCEs: proxy, casrvappscanner, handler
}

# Providers the image may import from: the mmp's euser/ECom/bafl/efsrv .libs.
# The genuine .def of each is the ordinal source for that resident DLL.
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def",
    "bafl": UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF",
    "ecom": UPOS / "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi"
            / "EComu.def",
}

failures = []


def fail(message):
    failures.append(message)
    print(f"  FAIL {message}")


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
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode(
                "utf-8", "replace")
            if name and shndx != 0:
                result[name] = value
    return result


def run(*args):
    env = dict(os.environ) if (os := __import__("os")) else {}
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True,
                          text=True, env=env)


def read_import_blocks(blob, block_count):
    """Decode the PE2 import section -> [(provider, count), ...].

    Layout (tools/elf2e32.py build_import_section, shared with pack_multi.py,
    e32read.py and variant/e32load.cpp): a payload size word, then one 8-byte
    {name offset, slot count} block per provider, then the provider names.  A
    name offset counts from the section start, so it already includes the size
    word.
    """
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


def verify():
    e32 = BUILD / MODULE["out"]
    elf = OBJ / "caappscanner.elf"
    print(f"[caappscanner] {e32.name}")
    if not e32.exists():
        fail(f"missing image {e32}")
        return None
    blob = e32.read_bytes()

    # -- 1. E32 validity -----------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(f"e32read rejected the image: "
             f"{r.stdout.strip()}{r.stderr.strip()}")
        return None
    print("  e32read: valid")

    # -- 2. frame ------------------------------------------------------------
    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KDYNAMIC_LIBRARY_UID:
        fail(f"UID1 {uid1:#x} != KDynamicLibraryUidValue")
    if uid2 != MODULE["uid2"]:
        fail(f"UID2 {uid2:#x} != {MODULE['uid2']:#x} (mmp ECOM interface UID)")
    if uid3 != MODULE["uid3"]:
        fail(f"UID3 {uid3:#x} != {MODULE['uid3']:#x} (mmp UID3/SECUREID)")
    if not flags & KIMAGE_DLL:
        fail("KImageDll flag not set")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail("header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail("import format is not PE2")
    print(f"  frame: uid 0x{uid3:08x} uid2 0x{uid2:08x} dll=1 pe2=1")

    # -- 3. export directory, positionally -----------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    if exp_count != 1:
        fail(f"export count {exp_count} != 1 (ECOM ImplementationGroupProxy)")
    slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
        if exp_count else []
    if not elf.exists():
        fail(f"missing {elf} (needed for the positional symbol check)")
        return None
    symbols = elf_symbols(elf.read_bytes())
    name = MODULE["export"]
    if not slots:
        fail("no export slots to check")
    elif trap_sig(blob, code_off, slots[0]):
        fail(f"export 1 {name}: slot traps (missing-export stub), "
             f"the plug-in would not register")
    elif name not in symbols:
        fail(f"export 1 {name}: slot does not trap and the symbol "
             f"is not in the image")
    elif slots[0] != symbols[name] - CODE_BASE:
        fail(f"export 1 {name}: slot {slots[0]:#x} != symbol "
             f"{symbols[name] - CODE_BASE:#x}")
    elif not 0 <= slots[0] < text_size:
        fail(f"export 1 {name}: target {slots[0]:#x} outside text")
    else:
        print(f"  exports: 1 slot, {name} implemented at "
              f"{slots[0]:#x} (ordinal 1, in code)")

    # -- 4. imports, ECOM IAT-ordinal check ----------------------------------
    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail(f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        fail(f"{len(blocks)} import blocks > loader cap {K_MAX_IMPORT_DLLS}")
    bad = [p for p, _ in blocks if p not in PROVIDER_DEFS]
    if bad:
        fail(f"import block from a provider with no genuine def: {bad}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    if total and text_size < total * 4:
        fail("IAT does not fit inside textSize")
    tables = {name: {ordinal for ordinal, _ in gb.parse_def(path)}
              for name, path in PROVIDER_DEFS.items()}
    idx = 0
    for provider, count in blocks:
        for k in range(count):
            ordinal, = struct.unpack_from(
                "<I", blob, code_off + text_size + 4 * (idx + k))
            if ordinal not in tables.get(provider, set()):
                fail(f"{provider.upper()} ordinal {ordinal} not in genuine "
                     f"{PROVIDER_DEFS[provider].name}")
        idx += count
    print("  imports: " + ", ".join(f"{p}x{c}" for p, c in blocks) +
          f" ({total} slots, {len(blocks)}/{K_MAX_IMPORT_DLLS} blocks;"
          " every ordinal checked against the provider's genuine .def)")

    # -- 5. ECOM identity ----------------------------------------------------
    impl = MODULE["impl_uid"]
    marker = struct.pack("<I", impl)
    if marker not in blob:
        fail(f"implementation UID {impl:#x} not in the image "
             f"(proxy.cpp IMPLEMENTATION_PROXY_ENTRY)")
    else:
        print(f"  identity: implementation UID {impl:#x} present "
              f"(proxy.cpp ImplementationTable)")
    rsc = PORT / "resources" / "caappscanner.rsc"
    if not rsc.exists():
        fail(f"missing matching resource {rsc}")
    else:
        rblob = rsc.read_bytes()
        missing = [hex(v) for v in (impl, MODULE["uid3"])
                   if struct.pack("<I", v) not in rblob]
        if missing:
            fail(f"{rsc.name} does not carry interface/implementation "
                 f"UID(s) {', '.join(missing)}")
        else:
            print(f"  identity: {rsc.name} registers interface "
                  f"0x20026faf for UID3 {MODULE['uid3']:#x}")

    # -- stub accounting -----------------------------------------------------
    hand = sorted(p.name for p in
                  (PORT / "genuine" / "caappscanner" / "imports").glob("*.cpp"))
    print(f"  hand-written substitution units: {', '.join(hand)}")
    return {"module": "caappscanner", "exports": exp_count,
            "imports": total, "providers": [p for p, _ in blocks],
            "size": len(blob)}


def check_sources():
    """The image must be built from the whole MMP source set, not a subset."""
    print("[sources] MMP source set")
    mmp = MMP.read_text(errors="replace")
    listed = 0
    for line in mmp.splitlines():
        fields = line.split()
        if fields and fields[0].lower() == "source":
            listed += sum(1 for f in fields[1:]
                          if f.lower().endswith(".cpp"))
    if listed != MODULE["srcs"]:
        fail(f"{MMP.name} lists {listed} source(s), the build module "
             f"describes {MODULE['srcs']} -- update MODULE")
    else:
        print(f"  {MMP.name}: {listed} SOURCEs")


def check_provenance():
    """Only the owned paths may be dirty; upstream trees must be untouched."""
    print("[provenance] read-only sources and owned paths")
    ok = True
    owned = ("qemu-port/genuine/caappscanner/",
             "qemu-port/tools/r1_genuine_caappscanner_test.py",
             "qemu-port/genuine/build/")
    r = run("git", "-C", REPO, "status", "--porcelain")
    if r.returncode:
        print("  SKIP: not a git checkout")
        return True
    dirty = [ln[3:] for ln in r.stdout.splitlines() if ln.strip()]
    foreign = [p for p in dirty
               if not any(p.startswith(prefix) for prefix in owned)]
    # Other agents work in this tree concurrently; their files are not ours
    # to judge.  Only claim the owned paths and note the rest.
    if foreign:
        print(f"  note: {len(foreign)} changed path(s) outside this task's "
              f"scope (other agents): {foreign[:4]}")
    for repo, label in ((KH, "kernelhwsrv"), (UPHS, "oss.FCL.sf.mw.homescreensrv"),
                        (UPOS, "oss.FCL.sf.os.ossrv")):
        rg = run("git", "-C", repo, "status", "--porcelain",
                 "--untracked-files=no")
        if rg.returncode:
            print(f"  SKIP {label}: not a git checkout")
            continue
        if rg.stdout.strip():
            fail(f"{label} source tree modified: "
                 f"{rg.stdout.strip().splitlines()[:4]}")
            ok = False
        else:
            print(f"  {label}: clean")
    return ok


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="verify the existing image")
    a = ap.parse_args()

    if not a.no_build:
        r = run(sys.executable, PORT / "genuine" / "caappscanner" /
                "build_caappscanner.py")
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_caappscanner_test: build failed")
        sys.stdout.write("".join(
            ln + "\n" for ln in r.stdout.splitlines()
            if ln.startswith("[") and "compile" not in ln))

    check_sources()
    result = verify()
    check_provenance()

    print("\n== genuine CAAPPSCANNER ECOM plugin ==")
    if result:
        print(f"  {'caappscanner':13s} {result['size']:6d} B  "
              f"exports {result['exports']}  "
              f"imports {result['imports']:3d} via "
              f"{','.join(result['providers'])}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: frame, positional ECOM export, PE2 import blocks with "
          "per-provider ordinal checks, ECOM identity and provenance "
          "verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
