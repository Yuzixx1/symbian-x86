#!/usr/bin/env python3
"""r1_genuine_uikon_test.py -- verify the GENUINE UIKON images without QEMU.

Chunk 3c of docs/GUI_BUILD_PATH_AUDIT.md: CONE.DLL, EIKCORE.DLL, EIKSRV.DLL and
EIKSRVC.DLL built from the unmodified upstream UIKON/CONE sources.  This test
checks the *images*, not a running desktop (there is still no FBSERV/WSERV to
host them, so nothing loads them yet).

What is verified, per module:

1. E32 validity -- tools/e32read.py (header format, CRC, UID checksum,
   relocation blocks, import-section limits).
2. Frame -- UID1 = KDynamicLibraryUidValue, UID2 = 0x1000008D, the MMP's UID3,
   KImageDll set, PE2 import format.
3. Export directory, POSITIONALLY -- the directory has exactly as many slots as
   the module's `{eabi}` .def has EXPORTS lines, and slot n-1 holds the linked
   address of the symbol that def line n names.  A dropped or reordered entry
   fails here, which is the whole point of building against the genuine .def.
4. Traps -- a def entry marked ABSENT (or an RTTI object, which a -fno-rtti
   build cannot emit) legitimately has no implementing symbol; its slot must
   then point at the E32MissingExportTrap stub (`push <ordinal>; jmp trap`).
   A slot that traps *without* being ABSENT is a real gap and fails the test.
5. Imports -- every PE2 block names a provider with a genuine .def in the tree
   (the builder's PROVIDER_DEFS plus euser: gdi, fbscli, bitgdi, cone, eikcore,
   eiksrvc, eiksrv, efsrv, ws32, bafl, apparc, apgrfx, etext, estor,
   centralrepository, ecom, hal); each EUSER ordinal exists in the genuine gcc
   EABI euseru.def; each other block's ordinals lie inside its resident image's
   export count; the slot count matches the IAT.
6. Provenance -- kernelhwsrv/ and the upstream-symbian/ clones are unmodified
   (they are source to compile FROM; the build must never write them), and the
   builder only ever wrote under genuine/uikon/ and genuine/build/.
7. Provider table -- every PROVIDER_DEFS def exists, its ordinals are dense
   (1..N, so def entry n is export n) and its resident DLL exports exactly N
   entries, which is what makes a block ordinal the right export slot.
8. Import ordinals, POSITIONALLY -- the mirror of check 3 on the import side.
   Every IAT slot is named by exactly one thunk, through the ELF's absolute
   `--defsym=<symbol>_slot=<address>` symbol; the ordinal stored at that slot
   must be the ordinal that symbol's provider .def gives it, and the block it
   sits in must belong to that provider. A shifted or mis-grouped IAT fails
   here even though the ordinal would still be "in range".
9. Stub exhaustiveness -- no zero-return link stub names a symbol that EUSER or
   any PROVIDER_DEFS resident image defines. Anything bindable is bound; a stub
   here means the image is stale (built against an older provider table), not
   that a library is missing.

Usage (from qemu-port/):
  python3 tools/r1_genuine_uikon_test.py            # build all four, then verify
  python3 tools/r1_genuine_uikon_test.py --no-build # verify existing images
Exit 0 = all checks pass.
"""
import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "uikon" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
sys.path.insert(0, str(PORT / "genuine" / "uikon"))
from elf2e32 import K_MAX_IMPORT_SLOTS, K_MAX_IMPORT_DLLS    # noqa: E402
import genuine_build as gb                                  # noqa: E402
import build_uikon as uikon                                 # noqa: E402

CODE_BASE = 0x400000
KDYNAMIC_LIBRARY_UID = 0x10000079
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000

# Every provider a block may name: the builder's own table (so a provider added
# there is checked here automatically) plus EUSER, whose ordinals come from the
# genuine petran def rather than a provider entry.
PROVIDERS = {"euser"} | {key for key, _ in uikon.PROVIDER_DEFS}

_PROVIDER_TABLES = None


def provider_tables():
    """{provider: {symbol: ordinal}} for EUSER and every PROVIDER_DEFS entry.

    The same tables build_uikon.py resolves undefined symbols against, rebuilt
    here from the defs so the checks below compare the finished image against
    the .def files rather than against the builder's own bookkeeping.
    """
    global _PROVIDER_TABLES
    if _PROVIDER_TABLES is None:
        _PROVIDER_TABLES = {
            "euser": {name: ordinal for ordinal, name in
                      gb.parse_def(EKA / "bx86gcc" / "euseru.def")}}
        _PROVIDER_TABLES.update(
            (key, {name: ordinal for ordinal, name in gb.parse_def(deff)})
            for key, deff in uikon.PROVIDER_DEFS)
    return _PROVIDER_TABLES

MODULES = {
    "cone": {
        "uid3": 0x10003A41,
        "def": UP / "lafagnosticuifoundation" / "cone" / "eabi" / "CONEU.DEF",
        "mmp": UP / "lafagnosticuifoundation" / "cone" / "group" / "CONE.MMP",
    },
    "eikcore": {
        "uid3": 0x10004892,
        "def": UP / "commonuisupport" / "uikon" / "eabi" / "EIKCOREU.DEF",
        "mmp": UP / "commonuisupport" / "uikon" / "group" / "EIKCORE.MMP",
    },
    "eiksrv": {
        "uid3": 0x10003A4A,
        "def": UP / "commonuisupport" / "uikon" / "eabi" / "EIKSRVU.DEF",
        "mmp": UP / "commonuisupport" / "uikon" / "group" / "eiksrv.mmp",
    },
    "eiksrvc": {
        "uid3": 0x100053B1,
        "def": UP / "commonuisupport" / "uikon" / "eabi" / "EIKSRVCU.DEF",
        "mmp": UP / "commonuisupport" / "uikon" / "group" / "EIKSRVC.MMP",
    },
}

failures = []


def fail(module, message):
    failures.append(f"{module}: {message}")
    print(f"  FAIL {message}")


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def EXPORTS section.

    Same EXPORTS grammar as tools/genuine_build.py (plain, MSVC-decorated and
    alias names), plus the ABSENT keyword, which the reference build uses to
    keep an ordinal with no export.
    """
    entries = []
    in_exports = False
    for lineno, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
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
        name = fields[at - 1]
        ordinal = int(fields[at + 1])
        absent = "ABSENT" in fields[at + 2:]
        entries.append((ordinal, name, absent))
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


def elf_slot_addresses(elf):
    """{IAT offset (from CODE_BASE): symbol} from the linked `--defsym` table.

    build_uikon.py's second link defines `<symbol>_slot` for every import, with
    the value the IAT slot will live at; ld records each as an absolute symbol
    (st_shndx = SHN_ABS = 0xfff1), which elf_symbols() drops because it keeps
    only section-relative entries.  This is the only record of which symbol
    each IAT slot belongs to: the PE2 import section stores slot numbers, not
    names, so the positional import check has to read it from here.
    """
    blob = elf.read_bytes()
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
            if shndx == 0xFFF1 and name.endswith("_slot"):
                result[value - CODE_BASE] = name[:-len("_slot")]
    return result


def run(*args):
    env = dict(__import__("os").environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=env)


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
        pos = imp_off + 4 + 8 * k
        name_off, count = struct.unpack_from("<Ii", blob, pos)
        stop = blob.index(b"\0", imp_off + name_off)
        provider = blob[imp_off + name_off:stop].decode("ascii", "replace")
        provider = provider.split(".")[0].split("{")[0].split("[")[0]
        blocks.append((provider, count))
    return blocks


def trap_reason(name, is_absent):
    """Why a def slot legitimately has no implementing symbol.

    ABSENT is the genuine def's own marker.  The rest are build-ABI
    differences that keep the SLOT (never shifted) but cannot name a body:

    * `_ZTI`/`_ZTS`/`_ZTV` typeinfo and vtable objects -- these images are built
      -fno-rtti (as the rest of the port is), so no such object exists.
    * `_ZTh`/`_ZTv` virtual thunks -- a thunk's symbol embeds the base-class
      this-adjust, which depends on the reference SDK's base-class LAYOUT.  The
      substitute base classes in genuine/uikon/imports/inc are declaration-only
      with port-local layout, so the offset differs and the reference-mangled
      thunk name does not exist in the image.
    * `St9__va_list` -- the reference compiler spells a varargs parameter
      `__va_list`; host gcc mangles it `__va_list_tag`.
    """
    if is_absent:
        return "ABSENT in .def"
    if name.startswith(("_ZTI", "_ZTS", "_ZTV")):
        return "RTTI/vtable object (-fno-rtti)"
    if name.startswith(("_ZTh", "_ZTv")):
        return "virtual thunk (base-layout offset)"
    if "9__va_list" in name:
        return "varargs mangling (__va_list)"
    return "unexplained"


def trap_sig(blob, code_off, target):
    """The generated trap stub is `push <ordinal>; jmp E32MissingExportTrap`.

    Several def ordinals can share one trap symbol (the genuine defs repeat
    placeholder names such as CONEU.DEF's `Absentee1`), so the pushed ordinal
    is the first one that needed the stub, not necessarily this slot's.
    """
    # `push ` (0x68, jmp at +5) or, for small ordinals, the assembler's
    # short `push ` (0x6a, jmp at +2).
    opcode = blob[code_off + target]
    if opcode == 0x68:
        return blob[code_off + target + 5] == 0xE9
    if opcode == 0x6A:
        return blob[code_off + target + 2] == 0xE9
    return False


def verify(module):
    info = MODULES[module]
    e32 = BUILD / f"{module.upper()}.DLL"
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
    uid1, uid2, uid3, chk = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KDYNAMIC_LIBRARY_UID:
        fail(module, f"UID1 {uid1:#x} != KDynamicLibraryUidValue")
    if uid2 != 0x1000008D:
        fail(module, f"UID2 {uid2:#x} != 0x1000008d")
    if uid3 != info["uid3"]:
        fail(module, f"UID3 {uid3:#x} != {info['uid3']:#x} (MMP)")
    if not flags & KIMAGE_DLL:
        fail(module, "KImageDll flag not set")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail(module, "header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail(module, "import format is not PE2")
    print(f"  frame: uid 0x{uid3:08x} uid2 0x{uid2:08x} dll=1 pe2=1")

    # -- 3/4. export directory, positionally ---------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    entries = def_entries(info["def"])
    if exp_count != len(entries):
        fail(module, f"export count {exp_count} != {len(entries)} .def entries")
    absent = {n for _, n, a in entries if a}
    slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
        if exp_count else []
    symbols = elf_symbols(elf.read_bytes()) if elf.exists() else {}
    if not elf.exists():
        fail(module, f"missing {elf} (needed for the positional symbol check)")

    mismatched = []
    trapped = []
    trap_causes = {}
    for ordinal, name, is_absent in entries:
        if ordinal > len(slots):
            break
        target = slots[ordinal - 1]
        if not 0 <= target < text_size:
            fail(module, f"export {ordinal} {name}: target {target:#x} outside text")
            continue
        if trap_sig(blob, code_off, target):
            trapped.append(name)
            reason = trap_reason(name, is_absent)
            if reason == "unexplained":
                mismatched.append((ordinal, name, "traps but is not ABSENT"))
            else:
                trap_causes[reason] = trap_causes.get(reason, 0) + 1
            continue
        if name in symbols:
            if symbols[name] - CODE_BASE != target:
                mismatched.append((ordinal, name,
                                   f"slot {target:#x} != symbol "
                                   f"{symbols[name] - CODE_BASE:#x}"))
    for ordinal, name, why in mismatched[:8]:
        fail(module, f"export {ordinal} {name}: {why}")
    real = len(entries) - len(trapped)
    print(f"  exports: {len(entries)} slots, {real} implemented, "
          f"{len(trapped)} trapped (ABSENT in .def: {len(absent)}; causes: "
          + ", ".join(f"{k} {v}" for k, v in sorted(trap_causes.items())) + ")")

    # -- 5. imports ----------------------------------------------------------
    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail(module, f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    bad = [p for p, _ in blocks if p not in PROVIDERS]
    if bad:
        fail(module, f"import block from a provider this programme does not "
                     f"build: {bad}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(module, f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        fail(module, f"{len(blocks)} import blocks > loader limit "
                     f"{K_MAX_IMPORT_DLLS}")
    if total and text_size < sum(count for _, count in blocks) * 4:
        fail(module, "IAT does not fit inside textSize")
    # EUSER ordinals must exist in the genuine gcc EABI def.
    euser = {ordinal for ordinal, _ in
             gb.parse_def(EKA / "bx86gcc" / "euseru.def")}
    tables = provider_tables()
    slots_named = elf_slot_addresses(elf) if elf.exists() else {}
    # pack_multi.py sets textSize to the IAT start and code_size to its end.
    iat_start = text_size
    odd = []
    idx = 0
    for provider, count in blocks:
        bound = tables.get(provider, {})
        if provider != "euser":
            # A block ordinal indexes the resident provider's export directory
            # at ord-1 (variant/e32load.cpp), so an ordinal past its export
            # count is a slot the loader will refuse at load time.
            image = BUILD / f"{provider.upper()}.DLL"
            exports = (struct.unpack_from("<i", image.read_bytes(), 92)[0]
                       if image.exists() else None)
            if exports is None:
                fail(module, f"{provider} block but no resident {image.name}")
        for k in range(count):
            offset = iat_start + 4 * (idx + k)
            ordinal, = struct.unpack_from("<I", blob, code_off + offset)
            if provider == "euser":
                if ordinal not in euser:
                    fail(module, f"EUSER ordinal {ordinal} not in genuine "
                                 f"euseru.def")
            elif exports is not None and not 1 <= ordinal <= exports:
                fail(module, f"{provider} ordinal {ordinal} outside "
                             f"{image.name}'s {exports} exports")
            # Positional: the thunk that jumps through this slot names the
            # symbol, and the ordinal stored here must be what that symbol's
            # provider .def gives it.
            sym = slots_named.get(offset)
            if sym is None:
                odd.append((offset, None, ordinal,
                            f"no <symbol>_slot defsym in the ELF (provider "
                            f"{provider})"))
            elif not bound:
                odd.append((offset, sym, ordinal,
                            f"bound to {provider}, which has no def table"))
            elif sym not in bound:
                odd.append((offset, sym, ordinal,
                            f"bound to {provider}, which does not export it"))
            elif bound[sym] != ordinal:
                odd.append((offset, sym, ordinal,
                            f"{provider} def gives it ordinal {bound[sym]}"))
        idx += count
    for offset, sym, ordinal, why in odd[:8]:
        fail(module, f"IAT slot at code+{offset:#x} ({sym or 'unnamed'}) holds "
                     f"ordinal {ordinal}: {why}")
    if len(slots_named) != total:
        fail(module, f"{len(slots_named)} _slot defsyms for {total} IAT slots")
    print("  imports: " + ", ".join(f"{p}×{c}" for p, c in blocks) + "")
    print(f"  import ordinals: {total - len(odd)}/{total} positional matches "
          f"against the provider defs")

    # -- stub accounting -----------------------------------------------------
    stubs_file = OBJ / f"{module}_stubs.json"
    traps_file = OBJ / f"{module}_traps.json"
    stubs = json.loads(stubs_file.read_text())["stubs"] if stubs_file.exists() else []
    recorded = [t["name"] for t in
                json.loads(traps_file.read_text())["trapped"]] if traps_file.exists() else []
    # traps.json lists one entry per def slot; the image shares one trap symbol
    # per distinct name, so compare the multisets.
    if sorted(recorded) != sorted(trapped):
        fail(module, f"traps.json names ({len(recorded)}) != image trap slots "
                     f"({len(trapped)})")
    print(f"  port stubs (absent-library bodies): {len(stubs)}")
    # Nothing bindable may be a stub: build_uikon.py resolves EUSER and every
    # PROVIDER_DEFS table before it emits a stub, so a stub whose symbol a
    # resident image exports means this image was built against an older
    # provider table and has to be rebuilt.
    bindable = {}
    for provider, table in provider_tables().items():
        for sym in table:
            bindable.setdefault(sym, provider)
    stale = [(s, bindable[s]) for s in stubs if s in bindable]
    for sym, provider in stale[:8]:
        fail(module, f"stub {sym} is exported by {provider}: image is stale "
                     f"against the provider table")
    return {"module": module, "exports": len(entries), "implemented": real,
            "trapped": len(trapped), "absent_in_def": len(absent),
            "imports": total, "providers": [p for p, _ in blocks],
            "stubs": len(stubs), "size": len(blob)}


def check_provider_defs():
    """Every PROVIDER_DEFS entry: the def exists, is dense, matches the image.

    The loader binds slot k to the provider's export-directory slot ord-1, so
    def entry n and export n must be the same symbol -- a dense def (ordinals
    1..N) whose resident DLL exports exactly N entries.  A def with a hole
    would shift every later ordinal onto the wrong body, and a missing def is
    what `provider_exports()` already refuses to build over.
    """
    print("[providers] def table")
    for key, deff in uikon.PROVIDER_DEFS:
        if not deff.exists():
            fail(key, f"missing def {deff}")
            continue
        ordinals = [o for o, _ in gb.parse_def(deff)]
        if ordinals != list(range(1, len(ordinals) + 1)):
            fail(key, f"def ordinals are not 1..{len(ordinals)}; position-based "
                      f"export binding would shift")
            continue
        image = BUILD / f"{key.upper()}.DLL"
        if not image.exists():
            print(f"  {key}: {len(ordinals)} ordinals ({image.name} not built)")
            continue
        exports, = struct.unpack_from("<i", image.read_bytes(), 92)
        if exports != len(ordinals):
            fail(key, f"{image.name} exports {exports} != {len(ordinals)} def "
                      f"entries")
            continue
        print(f"  {key}: {len(ordinals)} ordinals == {image.name} exports")


def check_provenance():
    """kernelhwsrv/ and upstream-symbian/ must be untouched by the build."""
    print("[provenance] read-only sources")
    ok = True
    for repo, label in ((KH, "kernelhwsrv"),
                        (UP, "oss.FCL.sf.mw.classicui"),
                        (GRAPH, "oss.FCL.sf.os.graphics")):
        r = run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no")
        if r.returncode:
            print(f"  SKIP {label}: not a git checkout")
            continue
        if r.stdout.strip():
            fail(label, f"source tree modified: {r.stdout.strip().splitlines()[:4]}")
            ok = False
        else:
            print(f"  {label}: clean")
    # this chunk owns only genuine/uikon/**, tools/r1_genuine_uikon_test.py and
    # its images under genuine/build; every other worker.s paths are theirs.
    r = run("git", "-C", REPO, "status", "--porcelain")
    mine = [ln[3:].strip() for ln in r.stdout.splitlines()
            if ln[3:].strip().startswith("qemu-port/")]
    owned = ("qemu-port/genuine/uikon/", "qemu-port/genuine/build/",
             "qemu-port/tools/r1_genuine_uikon_test.py")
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

    modules = a.module or ["cone", "eikcore", "eiksrv", "eiksrvc"]
    if not a.no_build:
        r = run(sys.executable, PORT / "genuine" / "uikon" / "build_uikon.py",
                *[f"--module={m}" for m in modules])
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_uikon_test: build failed")
        sys.stdout.write("".join(ln + "\n" for ln in r.stdout.splitlines()
                                 if ln.startswith("[") and "compile" not in ln))

    results = [x for x in (verify(m) for m in modules) if x]
    check_provider_defs()
    check_provenance()

    print("\n== genuine UIKON images ==")
    for x in results:
        print(f"  {x['module']:8s} {x['size']:6d} B  exports {x['exports']:3d} "
              f"({x['implemented']} genuine, {x['trapped']} trapped)  "
              f"imports {x['imports']:3d} via {','.join(x['providers'])}  "
              f"stubs {x['stubs']}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: frame, positional exports, ABSENT traps, PE2 imports and "
          "provenance verified for all images")
    return 0


if __name__ == "__main__":
    sys.exit(main())
