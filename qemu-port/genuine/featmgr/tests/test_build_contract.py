#!/usr/bin/env python3
"""test_build_contract.py -- build contract for genuine FEATMGR.DLL.

Narrow on purpose: it asserts the invariants that make this image *genuine*
rather than merely well-formed, and nothing else.

  1. genuine/featmgr/build_featmgr.py builds clean with ZERO port stubs and
     tools/e32read.py accepts the result.
  2. E32 header identity: UID1 KDynamicLibraryUidValue, UID2 0x1000008D,
     UID3 0x10005A2B (both from group/featmgr.mmp), matching UID checksum,
     valid header CRC, KImageDll, x86, PE2 import format, 2 provider refs.
  3. Export table: 58 positional ordinals, exactly the genuine
     eabi/featmgru.def names in def order (dense 1..58 -- the E32 export
     directory is ordinal-by-position, so a dropped or shifted entry would
     mis-bind every later ordinal).
  4. Ordinals 1/2/3 are FeatureManager::InitializeLibL, ::UnInitializeLib and
     ::FeatureSupported -- the three symbols the rest of the port binds -- and
     each target is the *compiled function* in .text, never a trap or a stub.
  5. The 14 trapped slots are exactly the ordinals the genuine def itself marks
     ABSENT (Dummy::Reserved03..Reserved16, 37..50), and every other slot's
     target equals the ELF FUNC symbol of its def name.  A non-ABSENT export
     with no source fails the build outright (see build_featmgr.py).
  6. Import blocks: exactly 2 PE2 blocks naming the resident euser and
     estor images; the IAT words at textSize are exactly the ordinals the
     genuine euseru.def / estor3.def give each imported symbol, in the order
     obj/featmgr_imports.json records; no imported ordinal is ABSENT in its
     def; and an imported symbol is never also an export.
  7. Not-a-stub / no fabricated feature answer: FeatureSupported's compiled
     body reaches the genuine UserSvr::DllTls import through
     FeatureManager::TlsData -> Dll::Tls, i.e. it reads real per-image TLS and
     answers from there.  A zero-returning substitute (or a constant feature
     table) could not have that call chain, and obj/featmgr_stubs.json must be
     empty for the chain to be there at all.

Usage (from qemu-port/):
  python3 genuine/featmgr/tests/test_build_contract.py
Exit 0 = PASS.
"""
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # genuine/featmgr/tests
CHUNK = HERE.parent                             # genuine/featmgr
PORT = CHUNK.parent.parent                      # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
FEATMGR = PDATA / "featuremgmt" / "featuremgr"
STORE = PDATA / "persistentstorage" / "store"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb                                   # noqa: E402
from elf2e32 import pe2_dll_name, K_IMAGE_IMP_FMT_PE2       # noqa: E402
from mke32 import (crc32_symbian, uid_checksum,              # noqa: E402
                   KImageCrcInitialiser, KDynamicLibraryUidValue)

IMAGE = PORT / "genuine" / "build" / "FEATMGR.DLL"
ELF = CHUNK / "obj" / "featmgr.elf"
DEF = FEATMGR / "eabi" / "featmgru.def"
EUSER_DEF = EKA / "bx86gcc" / "euseru.def"
ESTOR_DEF = STORE / "eabi" / "estor3.def"

CODE_BASE = 0x400000
UID2, UID3 = 0x1000008D, 0x10005A2B          # group/featmgr.mmp
N_EXPORTS = 58
ABSENT_ORDINALS = set(range(37, 51))         # Dummy::Reserved03..Reserved16

INITLIB = "_ZN14FeatureManager14InitializeLibLEv"
UNINITLIB = "_ZN14FeatureManager15UnInitializeLibEv"
SUPPORTED = "_ZN14FeatureManager16FeatureSupportedEi"
TLSDATA = "_ZN14FeatureManager7TlsDataEv"
DLL_TLS = "_ZN3Dll3TlsEv"
USERSVR_DLLTLS = "_ZN7UserSvr6DllTlsEi"
TRAP = "E32MissingExportTrap"

# Port glue that exists for the same reasons as genuine/wserv's: a PE2 image
# has no module handle, so Dll::Tls is keyed on this image's own UID3.
EXPECTED_TLS_KEY = UID3

failures = []


def check(cond, what, detail=""):
    if cond:
        print(f"  ok   {what}")
    else:
        print(f"  FAIL {what}{': ' + detail if detail else ''}")
        failures.append(what)


def rd(blob, off):
    return struct.unpack_from("<I", blob, off)[0]


def def_table(path):
    """ordinal -> name, and the set of ordinals the def marks ABSENT."""
    names, absent = {}, set()
    for line in Path(path).read_text(errors="replace").splitlines():
        code = line.split(";", 1)[0]
        if not code.strip() or code.strip().upper().startswith("EXPORTS"):
            continue
        marked = "ABSENT" in code
        try:
            entries = gb.parse_def_text("EXPORTS\n\t" + code.strip() + "\n",
                                        str(path))
        except ValueError:
            continue
        for ordinal, name in entries:
            names[ordinal] = name
            if marked:
                absent.add(ordinal)
    return names, absent


def elf_funcs(blob):
    """name -> (value, size, section index, is FUNC) for defined symbols."""
    shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, shoff + i * shentsize)
                for i in range(shnum)]
    out = {}
    for sec in sections:
        if sec[1] != 2:                        # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:
                       sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, size, info, _, shndx = \
                struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                               "replace")
            if name and shndx:
                out[name] = (value, size, shndx, info & 0xF == 2)
    return out


def call_targets(blob, code_off, func_value, func_size):
    """Direct `call rel32` targets inside one compiled function, as code
    offsets from CODE_BASE (the rel32 is measured from the end of the call)."""
    start = code_off + (func_value - CODE_BASE)
    out = set()
    for i in range(start, start + func_size - 5):
        if blob[i] == 0xE8:
            rel, = struct.unpack_from("<i", blob, i + 1)
            target = func_value + (i + 5 - start) + rel
            out.add(target - CODE_BASE)
    return out


def trap_stub(blob, code_off, target, trap_off):
    """Decode a `push $ordinal; jmp E32MissingExportTrap` stub at `target`.

    Returns the pushed ordinal when the jmp lands on the trap target, else
    None.  gcc picks push imm8 or imm32 by magnitude, so both are accepted.
    """
    off = code_off + target
    if blob[off] == 0x6A:                        # push imm8
        ordinal = blob[off + 1]
        nxt = off + 2
    elif blob[off] == 0x68:                      # push imm32
        ordinal = struct.unpack_from("<I", blob, off + 1)[0]
        nxt = off + 5
    else:
        return None
    if blob[nxt] != 0xE9:                        # jmp rel32
        return None
    rel, = struct.unpack_from("<i", blob, nxt + 1)
    if nxt + 5 + rel - code_off != trap_off:
        return None
    return ordinal


def main():
    print("== build ==")
    r = subprocess.run([sys.executable, str(CHUNK / "build_featmgr.py")],
                       cwd=str(PORT), capture_output=True, text=True)
    check(r.returncode == 0, "build_featmgr.py exits 0",
          (r.stdout + r.stderr).strip().splitlines()[-1] if r.returncode else "")
    if failures:
        return finish()
    stub_lines = [ln for ln in r.stdout.splitlines() if "stub " in ln]
    check(stub_lines == [], "build reports zero port stubs", str(stub_lines))
    check(not (CHUNK / "imports" / "featmgr_stubs.S").exists(),
          "no generated stub source exists to fall back on")

    r = subprocess.run([sys.executable, str(TOOLS / "e32read.py"),
                        str(IMAGE), "--quiet"], capture_output=True, text=True)
    check(r.returncode == 0, "tools/e32read.py validates the image",
          (r.stdout + r.stderr).strip())
    if not IMAGE.exists():
        check(False, "image exists", str(IMAGE))
        return finish()

    blob = IMAGE.read_bytes()
    code_off = rd(blob, 100)
    text_size = rd(blob, 96)

    print("== E32 header identity ==")
    check(rd(blob, 0) == KDynamicLibraryUidValue, "UID1 is KDynamicLibraryUidValue",
          hex(rd(blob, 0)))
    check(rd(blob, 4) == UID2, f"UID2 is the MMP's {UID2:#010x}", hex(rd(blob, 4)))
    check(rd(blob, 8) == UID3, f"UID3 is the MMP's {UID3:#010x}", hex(rd(blob, 8)))
    check(rd(blob, 12) == uid_checksum(KDynamicLibraryUidValue, UID2, UID3),
          "UID checksum matches")
    hdr = bytearray(blob[:code_off])
    struct.pack_into("<I", hdr, 20, KImageCrcInitialiser)
    check(rd(blob, 20) == crc32_symbian(bytes(hdr)), "header CRC matches")
    flags = rd(blob, 44)
    check(flags & 1 == 1, "KImageDll flag set")
    check(flags & 0xF0000000 == K_IMAGE_IMP_FMT_PE2, "PE2 import format",
          hex(flags & 0xF0000000))
    check(struct.unpack_from("<H", blob, 122)[0] == 0x1000, "CPU is x86")
    check(rd(blob, 16) == 0x434F5045, "EPOC signature")

    print("== export table ==")
    def_entries = gb.parse_def(DEF)
    def_names = {o: n for o, n in def_entries}
    def_order = [n for _, n in def_entries]
    exp_off, exp_count = rd(blob, 88), rd(blob, 92)
    check(len(def_entries) == N_EXPORTS,
          f"the genuine eabi/featmgru.def declares {N_EXPORTS} ordinals",
          str(len(def_entries)))
    check(sorted(def_names) == list(range(1, N_EXPORTS + 1)),
          "the def's ordinals are dense 1..58 (no gaps to shift)")
    check(exp_count == N_EXPORTS,
          f"export directory holds {N_EXPORTS} positional ordinals",
          str(exp_count))
    check(exp_off >= code_off and exp_off + 4 * exp_count <= code_off + text_size,
          "export directory lies inside the code region")
    targets = [rd(blob, exp_off + 4 * i) for i in range(exp_count)]
    check(all(t < text_size for t in targets),
          "every export target is inside .text")

    funcs = elf_funcs(ELF.read_bytes())
    trap_value = funcs.get(TRAP, (None, 0, 0, False))[0]
    check(trap_value is not None, "the ABSENT trap target is linked")
    trap_off = trap_value - CODE_BASE if trap_value is not None else -1

    # A trapped slot is a stub of the form `push $<its own ordinal>` followed
    # by `jmp E32MissingExportTrap`, so an exception dump names the slot.
    trapped = set()
    bad_traps = []
    for ordinal in def_names:
        decoded = trap_stub(blob, code_off, targets[ordinal - 1], trap_off)
        if decoded is None:
            continue
        if decoded != ordinal:
            bad_traps.append((ordinal, decoded))
        else:
            trapped.add(ordinal)
    check(bad_traps == [],
          "every trap stub pushes its own ordinal", str(bad_traps[:4]))
    check(trapped == ABSENT_ORDINALS,
          "exactly the def's ABSENT ordinals 37..50 are trapped",
          f"{sorted(trapped)} != {sorted(ABSENT_ORDINALS)}")
    check(all(def_names[o].startswith("_ZN15Dummy10Reserved")
              for o in ABSENT_ORDINALS),
          "the ABSENT ordinals are the upstream Dummy::ReservedNN reservations",
          str([def_names[o] for o in sorted(ABSENT_ORDINALS)][:2]))
    def_absent = def_table(DEF)[1]
    check(def_absent == ABSENT_ORDINALS,
          "the genuine def itself marks exactly ordinals 37..50 ABSENT",
          str(sorted(def_absent)))
    trap_manifest = json.loads((CHUNK / "obj" / "featmgr_traps.json").read_text())
    check({e["ordinal"] for e in trap_manifest["trapped"]} == ABSENT_ORDINALS,
          "the build's trap manifest is exactly those ordinals",
          str(sorted(e["ordinal"] for e in trap_manifest["trapped"])))

    print("== ordinals 1/2/3 are the compiled FeatureManager API ==")
    check([def_names[1], def_names[2], def_names[3]] ==
          [INITLIB, UNINITLIB, SUPPORTED],
          "def ordinals 1/2/3 are InitializeLibL / UnInitializeLib / "
          "FeatureSupported",
          str([def_names[1], def_names[2], def_names[3]]))
    for ordinal in (1, 2, 3):
        name = def_names[ordinal]
        value, size, _, is_func = funcs.get(name, (None, 0, 0, False))
        check(is_func, f"ord {ordinal} {name} is a FUNC symbol")
        check(value is not None and value - CODE_BASE == targets[ordinal - 1],
              f"ord {ordinal} target is the compiled function, not a trap",
              f"elf {value - CODE_BASE:#x} vs image "
              f"{targets[ordinal - 1]:#x}" if value else "")
        check(size > 8, f"ord {ordinal} body is {size} bytes, not a constant "
                        f"return", str(size))

    # Every non-ABSENT slot must resolve to its compiled def name.
    mismatched = [(o, def_names[o]) for o in def_names
                  if o not in ABSENT_ORDINALS
                  and funcs.get(def_names[o], (None,))[0] is not None
                  and funcs[def_names[o]][0] - CODE_BASE != targets[o - 1]]
    check(mismatched == [],
          "every implemented slot's target is its def name's ELF function",
          str(mismatched[:4]))
    implemented = [o for o in def_names if o not in ABSENT_ORDINALS]
    check(all(def_names[o] in funcs for o in implemented),
          f"all {len(implemented)} implemented def names are compiled",
          str([def_names[o] for o in implemented if def_names[o] not in funcs]))

    print("== import blocks ==")
    imp_off = rd(blob, 108)
    blocks_n = rd(blob, 84)
    manifest = json.loads((CHUNK / "obj" / "featmgr_imports.json").read_text())
    imports = manifest["imports"]
    check(blocks_n == 2, "two PE2 import blocks (euser + estor)",
          str(blocks_n))
    providers = []
    total = 0
    size, = struct.unpack_from("<I", blob, imp_off)
    for b in range(blocks_n):
        blk = imp_off + 4 + 8 * b
        name_off, count = struct.unpack_from("<Ii", blob, blk)
        name = blob[imp_off + name_off:imp_off + 4 + size].split(b"\0", 1)[0]
        providers.append((name, count, total))
        total += count
    check([n for n, _, _ in providers] == [pe2_dll_name("euser").split(b"\0", 1)[0],
                                           pe2_dll_name("estor").split(b"\0", 1)[0]],
          "blocks name the resident euser and estor images, in order",
          str([n for n, _, _ in providers]))
    check(sum(c for _, c, _ in providers) == len(imports),
          f"the {len(imports)} recorded imports fill every IAT slot",
          f"{total} vs {len(imports)}")

    defs = {"euser": def_table(EUSER_DEF), "estor": def_table(ESTOR_DEF)}
    tables = {k: {n: o for o, n in v[0].items()} for k, v in defs.items()}
    absent = {k: v[1] for k, v in defs.items()}
    bad = []
    for imp in imports:
        sym, prov, ordinal = imp["symbol"], imp["provider"], imp["ordinal"]
        if prov not in tables:
            bad.append((sym, "unknown provider", prov))
        elif tables[prov].get(sym) != ordinal:
            bad.append((sym, prov, ordinal, tables[prov].get(sym)))
        elif ordinal in absent[prov]:
            bad.append((sym, prov, "ABSENT", ordinal))
    check(bad == [], "every import's ordinal is that symbol's genuine def "
                     "ordinal and not ABSENT", str(bad[:4]))

    iat = [rd(blob, code_off + text_size + 4 * k) for k in range(len(imports))]
    check(iat == [imp["ordinal"] for imp in imports],
          "IAT ordinals match the recorded genuine def ordinals, in order")

    exported = set(def_names.values())
    check(not (exported & {imp["symbol"] for imp in imports}),
          "no symbol is both imported and exported")
    exported_face = {INITLIB, UNINITLIB, SUPPORTED}
    check(not (exported_face & {imp["symbol"] for imp in imports}),
          "FeatureManager's own entry points are exported, not imported")

    print("== no fabricated feature answer ==")
    # FeatureSupported -> FeatureManager::TlsData -> Dll::Tls -> genuine
    # UserSvr::DllTls import.  A zero-returning stub or a baked-in feature
    # table cannot have that chain.
    fs = funcs.get(SUPPORTED, (None, 0, 0, False))
    tls = funcs.get(TLSDATA, (None, 0, 0, False))
    dlltls = funcs.get(DLL_TLS, (None, 0, 0, False))
    check(fs[0] is not None and tls[0] is not None and dlltls[0] is not None,
          "FeatureSupported, TlsData and Dll::Tls are all linked")
    fs_calls = call_targets(blob, code_off, fs[0], fs[1]) if fs[0] else set()
    check(tls[0] is not None and tls[0] - CODE_BASE in fs_calls,
          "FeatureSupported calls FeatureManager::TlsData (reads real TLS)")
    tls_calls = call_targets(blob, code_off, tls[0], tls[1]) if tls[0] else set()
    check(dlltls[0] is not None and dlltls[0] - CODE_BASE in tls_calls,
          "TlsData calls Dll::Tls")
    dll_tls = funcs.get(USERSVR_DLLTLS, (None, 0, 0, False))
    dlltls_calls = (call_targets(blob, code_off, dlltls[0], dlltls[1])
                    if dlltls[0] else set())
    check(dll_tls[0] is not None and dll_tls[0] - CODE_BASE in dlltls_calls,
          "Dll::Tls calls the genuine UserSvr::DllTls import thunk")
    tls_key = (struct.pack("<I", EXPECTED_TLS_KEY) in
               blob[code_off + (dlltls[0] - CODE_BASE):
                    code_off + (dlltls[0] - CODE_BASE) + dlltls[1]]
               if dlltls[0] else False)
    check(tls_key, f"Dll::Tls keys TLS on this image's UID3 {UID3:#010x}",
          "(the port has no module handle; see imports/port_shims.cpp)")
    stub_manifest = json.loads((CHUNK / "obj" / "featmgr_stubs.json").read_text())
    check(stub_manifest["stubs"] == [],
          "obj/featmgr_stubs.json is empty (nothing substitutes a provider)",
          str(stub_manifest["stubs"]))
    return finish()


def finish():
    if failures:
        print(f"FAIL: {len(failures)} check(s) failed")
        return 1
    print("PASS: genuine FEATMGR.DLL build contract holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
