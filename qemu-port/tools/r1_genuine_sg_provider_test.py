#!/usr/bin/env python3
"""r1_genuine_sg_provider_test.py -- verify the GENUINE SG.DLL provider image.

SG.DLL is the graphics-resource provider that FBSERV and FBSCLI import from.
`variant/e32load.cpp` resolves a PE2 import block by normalising the provider
name it carries (`ResidentKeyFromImportName`: stop at '.'/'{'/'[', lower-case)
and then reading `\\<KEY uppercased>.DLL` from the boot volume
(`ResidentLoad`, e32load.cpp:755), so both halves of that contract are checked
here: the image name/key pair, and the ordinals its callers ask for.

This is a static check of the built artifact -- no QEMU, no kernel boot, no
build.  Every assertion is re-derived from the genuine defs and from the linked
ELF, never from build_sg.py's own JSON:

  1. tools/e32read.py accepts genuine/build/SG.DLL (header CRC, uid checksum,
     import/reloc walk, export dir, PE2 IAT).
  2. Header identity: UID1 = KDynamicLibraryUidValue + the DLL flag, UID2/UID3 =
     the genuine sgresource.mmh pair 0x1000008D/0x102872C5, import format PE2,
     one import block (EUSER only).
  3. Export table, positional: exp_count = 14 + 5 = 19, i.e. every line of
     graphicsresourceinterface/eabi/sgresourceu.def followed by every line of
     graphicsresourceimplementation/eabi/sgextensionu.def.  For each ordinal the
     image's export-directory entry is decoded and must reach that def's mangled
     symbol as it appears in the linked ELF:
         implemented  E8 rel32 (call SgRunStaticConstructors) + E9 rel32 -> sym
         trapped      push <ordinal> + E9 rel32 -> E32MissingExportTrap
     Ordinals 1..14 must be implemented (the RSg* API is real code); 15..19 must
     be the SgExtension trap block.
  4. Static initialisers: sgdriver.cpp's `XSgDriverPls gPls` constructor is the
     image's only .init_array entry and it must sit in the data section with a
     data relocation, because the port loader never runs a resident DLL's
     initialisers -- the export veneers do.
  5. Caller coverage: FBSERV.E32 carries 6 `sg` slots and FBSCLI.DLL 2.  Their
     ordinals must be 4,5,9,1,2,6 and 4,5, must fall inside the implemented
     (non-trapped) interface block, and must be <= SG.DLL's export count -- the
     loader rejects a block that asks for more ordinals than the provider
     exports (e32load.cpp:947).
  6. The loader key: each caller's block name normalises to `sg`, and
     `SG.DLL` is what `\\` + key.upper() + `.DLL` names.

Missing artifacts print RESULT: SKIP and exit 0 (the convention of
r1_genuine_hal_test.py for a probe that is not part of the boot chain's own
inputs); `--require` turns that into a failure so a gate cannot pass on a
missing image.  Usage:

  python3 tools/r1_genuine_sg_provider_test.py [--require] [--verbose]

Exit 0 = PASS or SKIP, 1 = FAIL.
"""
import argparse
import os
import struct
import subprocess
import sys

PORT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(PORT)
sys.path.insert(0, PORT + "/tools")

import genuine_build as gb                      # noqa: E402 (parse_def only)

UP = REPO + "/upstream-symbian/oss.FCL.sf.os.graphics/graphicsresourceservices"
EKA = REPO + "/kernelhwsrv/kernel/eka"

E32READ = PORT + "/tools/e32read.py"
SG_DLL = PORT + "/genuine/build/SG.DLL"
SG_ELF = PORT + "/genuine/providers/sg/obj/sg.elf"
FBSERV = PORT + "/genuine/build/FBSERV.E32"
FBSCLI = PORT + "/genuine/build/FBSCLI.DLL"
EUSER = PORT + "/EUSER.DLL"

EUSER_DEF = EKA + "/bx86gcc/euseru.def"
SGRES_DEF = UP + "/graphicsresourceinterface/eabi/sgresourceu.def"
SGEXT_DEF = UP + "/graphicsresourceimplementation/eabi/sgextensionu.def"

KEY = "sg"
IMAGE = "SG.DLL"
UID1_DLL = 0x10000079
UID2 = 0x1000008D
UID3 = 0x102872C5
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_PE2 = 0x20000000
KIMAGE_IMP_MASK = 0xF0000000
CODE_BASE = 0x400000

# The interface block is real code; the SgExtension block is trapped (its
# sources are KEXT code needing <nklib.h>).
INTERFACE_SLOTS = 14
EXTENSION_SLOTS = 5

# What the two callers import from this provider, in IAT order, as read from
# their PE2 import blocks.
CALLERS = [
    ("FBSERV.E32", FBSERV, [4, 5, 9, 1, 2, 6]),
    ("FBSCLI.DLL", FBSCLI, [4, 5]),
]


class Report:
    def __init__(self, verbose=False):
        self.failures = []
        self.verbose = verbose

    def ok(self, text):
        print("OK  " + text)

    def fail(self, text):
        print("FAIL " + text)
        self.failures.append(text)

    def check(self, cond, good, bad):
        if cond:
            self.ok(good)
        else:
            self.fail(bad)
        return cond

    def note(self, text):
        if self.verbose:
            print("    " + text)


# -- readers -----------------------------------------------------------------
def elf_symbols(path):
    """{name: (value, shndx)} from an ELF32-i386 symbol table."""
    blob = open(path, "rb").read()
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:                      # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def e32_header(blob):
    """The header fields the checks below need, from an E32 image."""
    (uid1, uid2, uid3, _chk) = struct.unpack_from("<4I", blob, 0)
    (flags,) = struct.unpack_from("<I", blob, 44)
    (code_size, data_size) = struct.unpack_from("<2i", blob, 48)
    (bss_size,) = struct.unpack_from("<i", blob, 60)
    (dll_refs,) = struct.unpack_from("<i", blob, 84)
    (exp_off, exp_count) = struct.unpack_from("<2I", blob, 88)
    (text_size,) = struct.unpack_from("<i", blob, 96)
    (code_off, data_off, imp_off) = struct.unpack_from("<3I", blob, 100)
    (data_reloc_off,) = struct.unpack_from("<I", blob, 116)
    return {"uid1": uid1, "uid2": uid2, "uid3": uid3, "flags": flags,
            "code_size": code_size, "data_size": data_size, "bss": bss_size,
            "dll_refs": dll_refs, "exp_off": exp_off, "exp_count": exp_count,
            "text_size": text_size, "code_off": code_off,
            "data_off": data_off, "imp_off": imp_off,
            "data_reloc_off": data_reloc_off}


def import_blocks(blob, hdr):
    """[(key, raw name, [ordinals])] from a PE2 import section."""
    out, total = [], 0
    for b in range(hdr["dll_refs"]):
        blk = hdr["imp_off"] + 4 + 8 * b
        name_off, count = struct.unpack_from("<Ii", blob, blk)
        nm = hdr["imp_off"] + name_off
        raw = blob[nm:blob.index(b"\0", nm)].decode("ascii", "replace")
        ords = [struct.unpack_from("<I", blob,
                                   hdr["code_off"] + hdr["text_size"] + 4 * k)[0]
                for k in range(total, total + count)]
        out.append((loader_key(raw), raw, ords))
        total += count
    return out


def loader_key(name):
    """variant/e32load.cpp ResidentKeyFromImportName, in Python."""
    key = ""
    for ch in name:
        if ch in ".[{\0":
            break
        key += ch.lower()
    return key


def export_targets(blob, hdr):
    return [struct.unpack_from("<I", blob, hdr["exp_off"] + 4 * i)[0]
            for i in range(hdr["exp_count"])]


# -- the checks --------------------------------------------------------------
def check_e32read(rep):
    r = subprocess.run([sys.executable, E32READ, SG_DLL], capture_output=True,
                       text=True)
    line = (r.stdout.strip().splitlines() or [""])[-1]
    rep.note(line)
    if not rep.check(r.returncode == 0, "e32read.py accepts SG.DLL",
                     "e32read.py rejected SG.DLL: "
                     + (r.stdout + r.stderr).strip().replace("\n", " / ")):
        return False
    return True


def check_header(rep, blob, hdr):
    good = hdr["uid1"] == UID1_DLL and hdr["uid2"] == UID2 and \
        hdr["uid3"] == UID3 and (hdr["flags"] & KIMAGE_DLL) and \
        (hdr["flags"] & KIMAGE_IMP_MASK) == KIMAGE_IMP_PE2 and \
        hdr["dll_refs"] >= 1
    rep.check(good, f"header: DLL uid1={hdr['uid1']:#010x} uid2={hdr['uid2']:#010x} "
                    f"uid3={hdr['uid3']:#010x} PE2 refs={hdr['dll_refs']}",
              "header mismatch: " + repr({k: hex(v) if isinstance(v, int) else v
                                          for k, v in hdr.items()
                                          if k in ("uid1", "uid2", "uid3",
                                                   "flags", "dll_refs")}))
    blocks = import_blocks(blob, hdr)
    keys = [k for k, _, _ in blocks]
    rep.check(keys == ["euser"],
              f"SG.DLL imports only EUSER ({len(blocks[0][2])} slot(s))",
              f"SG.DLL import providers are {keys}, expected ['euser']")
    return blocks


def check_exports(rep, blob, hdr, symbols):
    """Ordinal n -> the def's n-th mangled symbol, positionally."""
    table = []
    for module, deff in (("sgresource", SGRES_DEF), ("sgextension", SGEXT_DEF)):
        entries = gb.parse_def(deff)
        got = [ordinal for ordinal, _ in entries]
        if got != list(range(1, len(entries) + 1)):
            rep.fail(f"{module} def is not numbered 1..{len(entries)}: {got}")
            return False
        table += [(module, name) for _, name in entries]
    if not rep.check(hdr["exp_count"] == len(table) == INTERFACE_SLOTS + EXTENSION_SLOTS,
                     f"export count {len(table)} = {INTERFACE_SLOTS} sgresourceu.def "
                     f"+ {EXTENSION_SLOTS} sgextensionu.def",
                     f"export count {hdr['exp_count']} != {len(table)} def lines"):
        return False

    code = blob[hdr["code_off"]:hdr["code_off"] + hdr["code_size"]]
    targets = export_targets(blob, hdr)
    init_runner = symbols.get("SgRunStaticConstructors")
    trap_sym = symbols.get("E32MissingExportTrap")
    if init_runner is None or trap_sym is None:
        rep.fail("sg.elf lacks SgRunStaticConstructors/E32MissingExportTrap")
        return False
    init_off = init_runner[0] - CODE_BASE
    trap_off = trap_sym[0] - CODE_BASE

    bad, seen = 0, {}
    for index, (module, name) in enumerate(table):
        ordinal = index + 1
        target = targets[index]
        if target in seen:
            rep.fail(f"export {ordinal} {name} shares code offset with "
                     f"export {seen[target]}")
            bad += 1
            continue
        seen[target] = ordinal
        sym = symbols.get(name)
        if sym is None:
            rep.fail(f"export {ordinal} ({module}) {name} is absent from sg.elf")
            bad += 1
            continue
        body = sym[0] - CODE_BASE
        expected_trap = module == "sgextension"
        at = code[target:target + 10]
        if len(at) < 7:
            rep.fail(f"export {ordinal} target {target:#x} outside code")
            bad += 1
            continue
        if expected_trap:
            # `push <ordinal>` encodes as 68 imm32 or 6a imm8 -- gas picks the
            # short form whenever the ordinal fits in a byte.
            if at[0] == 0x68:
                pushed, jmp_at = struct.unpack_from("<I", at, 1)[0], 5
            elif at[0] == 0x6A:
                pushed, jmp_at = at[1], 2
            else:
                rep.fail(f"export {ordinal} {name}: not a `push <ordinal>` "
                         f"trap stub (opcode {at[0]:#x})")
                bad += 1
                continue
            if pushed != ordinal:
                rep.fail(f"export {ordinal} {name}: trap stub pushes {pushed}")
                bad += 1
                continue
            if at[jmp_at] != 0xE9:
                rep.fail(f"export {ordinal} {name}: trap stub has no jmp")
                bad += 1
                continue
            rel, = struct.unpack_from("<i", at, jmp_at + 1)
            dest = target + jmp_at + 5 + rel
            if dest != trap_off:
                rep.fail(f"export {ordinal} {name}: trap jmp {dest:#x} != "
                         f"E32MissingExportTrap {trap_off:#x}")
                bad += 1
            continue
        # implemented: call the static-constructor runner, then jump to the body
        if at[0] != 0xE8:
            rep.fail(f"export {ordinal} {name}: veneer does not call the "
                     f"initialiser runner (opcode {at[0]:#x})")
            bad += 1
            continue
        rel, = struct.unpack_from("<i", at, 1)
        if target + 5 + rel != init_off:
            rep.fail(f"export {ordinal} {name}: veneer call target "
                     f"{target + 5 + rel:#x} != SgRunStaticConstructors "
                     f"{init_off:#x}")
            bad += 1
            continue
        if at[5] != 0xE9:
            rep.fail(f"export {ordinal} {name}: veneer has no jmp")
            bad += 1
            continue
        rel, = struct.unpack_from("<i", at, 6)
        if target + 10 + rel != body:
            rep.fail(f"export {ordinal} {name}: veneer jumps to "
                     f"{target + 10 + rel:#x}, def symbol is at {body:#x}")
            bad += 1
        rep.note(f"export {ordinal:2d} {module:12s} {name} -> code+{body:#x}")
    rep.check(bad == 0,
              f"all {len(table)} exports resolve positionally to the def symbol "
              f"({INTERFACE_SLOTS} implemented, {EXTENSION_SLOTS} trapped)",
              f"{bad} export(s) do not resolve to the def symbol at their ordinal")

    # Caller-visible invariant: the loader rejects a block that names more
    # ordinals than the provider exports (e32load.cpp:947 dll->iExpN < count).
    rep.check(hdr["exp_count"] >= INTERFACE_SLOTS,
              f"provider exports {hdr['exp_count']} >= the {INTERFACE_SLOTS} "
              f"interface ordinals callers ask for",
              "provider exports fewer ordinals than its interface block")
    return bad == 0


def check_static_ctors(rep, blob, hdr, symbols):
    """The gPls constructor must be in .data and reachable, not in a ctor section."""
    inits = [name for name in symbols if name.startswith("_GLOBAL__sub_I_")]
    if not rep.check(len(inits) == 1,
                     f"one static initialiser in the image ({inits[0]})"
                     if inits else "static initialiser present",
                     f"expected exactly one .init_array entry, found {inits}"):
        return False
    off = symbols[inits[0]][0] - CODE_BASE
    if not rep.check(0 <= off < hdr["text_size"],
                     f"static initialiser at code+{off:#x} inside the text region",
                     f"static initialiser at code+{off:#x} outside the text "
                     f"region (<{hdr['text_size']:#x})"):
        return False
    if not rep.check(hdr["data_size"] >= 4 and hdr["data_reloc_off"] != 0,
                     f".init_array folded into .data ({hdr['data_size']} byte(s), "
                     f"relocation section at {hdr['data_reloc_off']:#x})",
                     ".data/.init_array missing: the constructor would never run"):
        return False
    words = [struct.unpack_from("<I", blob, hdr["data_off"] + 4 * i)[0]
             for i in range(hdr["data_size"] // 4)]
    rep.check(words and words[0] - CODE_BASE == off,
              f".data links the initialiser ({words[0]:#x} -> code+{off:#x}), "
              f"run by the export veneers",
              f".data holds {[hex(w) for w in words]}, expected the initialiser "
              f"at {CODE_BASE + off:#x}")
    return True


def check_imports_match_euser(rep, blob, hdr, blocks):
    """SG's own EUSER ordinals must all be real entries of the genuine def."""
    table = dict(gb.parse_def(EUSER_DEF))
    ordinals = blocks[0][2]
    missing = [o for o in ordinals if o not in table]
    dupes = len(ordinals) != len(set(ordinals))
    rep.check(not missing and not dupes,
              f"SG.DLL's {len(ordinals)} EUSER ordinal(s) all resolve "
              f"(and are distinct)",
              f"EUSER ordinals with no def entry: {missing[:8]}"
              + (" (duplicates in the IAT)" if dupes else ""))
    # The loader refuses a block asking for more ordinals than the resident DLL
    # exports (e32load.cpp:947), so the highest ordinal must fit EUSER.DLL.
    if os.path.exists(EUSER):
        euser_hdr = e32_header(open(EUSER, "rb").read())
        rep.check(euser_hdr["exp_count"] >= max(ordinals),
                  f"max EUSER ordinal {max(ordinals)} <= EUSER.DLL's "
                  f"{euser_hdr['exp_count']} exports",
                  f"ordinal {max(ordinals)} exceeds EUSER.DLL's "
                  f"{euser_hdr['exp_count']} exports")
    else:
        rep.note(f"{EUSER} absent: ordinal-vs-export-count check skipped")
    return not missing and not dupes


def check_callers(rep, sg_hdr):
    ok = True
    for label, path, expect in CALLERS:
        if not os.path.exists(path):
            ok = rep.check(False, "", f"{label} missing: {path}") and ok
            continue
        blob = open(path, "rb").read()
        hdr = e32_header(blob)
        blocks = import_blocks(blob, hdr)
        match = [b for b in blocks if b[0] == KEY]
        if not rep.check(len(match) == 1,
                         f"{label} carries one '{KEY}' import block",
                         f"{label} has {len(match)} '{KEY}' blocks "
                         f"(providers {[k for k, _, _ in blocks]})"):
            ok = False
            continue
        _, raw_name, ordinals = match[0]
        rep.check(ordinals == expect,
                  f"{label} {KEY} ordinals {ordinals} (from '{raw_name}')",
                  f"{label} {KEY} ordinals {ordinals} != expected {expect}")
        inside = [o for o in ordinals if 1 <= o <= INTERFACE_SLOTS]
        rep.check(len(inside) == len(ordinals),
                  f"{label}: every ordinal is inside the {INTERFACE_SLOTS} "
                  f"implemented interface slots",
                  f"{label} imports trapped/absent sg ordinals "
                  f"{sorted(set(ordinals) - set(inside))}")
        rep.check(sg_hdr["exp_count"] >= len(ordinals),
                  f"{label} asks for {len(ordinals)} <= SG.DLL's "
                  f"{sg_hdr['exp_count']} exports",
                  f"{label} asks for {len(ordinals)} ordinals but SG.DLL "
                  f"exports {sg_hdr['exp_count']}")
        table = dict(gb.parse_def(SGRES_DEF))
        names = [table.get(o, "?") for o in ordinals]
        rep.note(f"{label}: " + ", ".join(f"{o}:{n}" for o, n in
                                          zip(ordinals, names)))
        ok = ok and ordinals == expect and len(inside) == len(ordinals)
    return ok


def check_loader_name(rep):
    key = loader_key(IMAGE.lower() + ".dll")
    path = "\\" + KEY.upper() + ".DLL"
    rep.check(key == KEY and path == "\\" + IMAGE and os.path.exists(SG_DLL),
              f"loader key '{key}' -> '{path}' exists on the boot volume",
              f"loader key '{key}' does not name {IMAGE}")
    return key == KEY


class SilentReport(Report):
    """A Report used by the negative controls: collect, never print.

    The mutated images are expected to fail, so echoing their FAIL lines would
    read as a real failure of the image under test.
    """

    def ok(self, text):
        pass

    def fail(self, text):
        self.failures.append(text)

    def note(self, text):
        pass


def negative_controls(blob, hdr, symbols):
    """The checks must bite: mutate a copy and require a failure.

    Pure structural decodes only -- no CRC recompute and no e32read.py, so a
    mutated copy can be fed straight back into the export and .data checks.
    """
    cases = []

    swapped = bytearray(blob)
    a = struct.unpack_from("<I", swapped, hdr["exp_off"])[0]
    b = struct.unpack_from("<I", swapped, hdr["exp_off"] + 4)[0]
    struct.pack_into("<II", swapped, hdr["exp_off"], b, a)
    cases.append(("two export entries swapped", swapped))

    hijacked = bytearray(blob)
    target = struct.unpack_from("<I", hijacked, hdr["exp_off"])[0]
    # Point export 1's veneer `jmp` at export 2's body instead of its own.
    rel, = struct.unpack_from("<i", hijacked, hdr["code_off"] + target + 6)
    dest = target + 10 + rel
    other = struct.unpack_from("<I", hijacked, hdr["exp_off"] + 4)[0] + 10
    struct.pack_into("<i", hijacked, hdr["code_off"] + target + 6,
                     other - (target + 10))
    cases.append((f"export 1 veneer hijacked to {other:#x} (was {dest:#x})",
                  hijacked))

    unlinked = bytearray(blob)
    if hdr["data_size"] >= 4:
        struct.pack_into("<I", unlinked, hdr["data_off"], 0)
    cases.append((".init_array entry cleared", unlinked))

    caught = 0
    for label, mutated in cases:
        sub = SilentReport(False)
        check_exports(sub, bytes(mutated), hdr, symbols)
        check_static_ctors(sub, bytes(mutated), hdr, symbols)
        if sub.failures:
            caught += 1
        else:
            print(f"FAIL negative control not detected: {label}")
    print(f"{'OK ' if caught == len(cases) else 'FAIL'} "
          f"{caught}/{len(cases)} mutated images rejected "
          f"(export swap, veneer hijack, unlinked initialiser)")
    return caught == len(cases)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--require", action="store_true",
                    help="FAIL instead of SKIP when an artifact is missing")
    ap.add_argument("--verbose", "-v", action="store_true",
                    help="print the per-ordinal mapping")
    args = ap.parse_args()

    missing = [p for p in (SG_DLL, SG_ELF, FBSERV, FBSCLI) if not os.path.exists(p)]
    if missing:
        print("missing: " + ", ".join(missing))
        if args.require:
            print("RESULT: FAIL (artifacts missing; run "
                  "genuine/providers/sg/build_sg.py)")
            return 1
        print("RESULT: SKIP (run genuine/providers/sg/build_sg.py first)")
        return 0

    rep = Report(args.verbose)
    blob = open(SG_DLL, "rb").read()
    hdr = e32_header(blob)
    symbols = elf_symbols(SG_ELF)

    if not check_e32read(rep):
        print("RESULT: FAIL (SG.DLL is not a valid E32 image)")
        return 1
    blocks = check_header(rep, blob, hdr)
    check_imports_match_euser(rep, blob, hdr, blocks)
    check_exports(rep, blob, hdr, symbols)
    check_static_ctors(rep, blob, hdr, symbols)
    check_callers(rep, hdr)
    check_loader_name(rep)
    negative_controls(blob, hdr, symbols)

    if rep.failures:
        print(f"RESULT: FAIL ({len(rep.failures)} check(s))")
        return 1
    print(f"RESULT: PASS (genuine SG.DLL: {hdr['exp_count']} exports, "
          f"{len(blocks[0][2])} EUSER imports, FBSERV/FBSCLI sg blocks bound)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
