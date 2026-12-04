#!/usr/bin/env python3
"""r1_genuine_wsgd_provider_test.py -- structural proof for the GENUINE
WSGRAPHICDRAWER.DLL provider.

Builds (unless --no-build) and validates the provider that the window server
imports 29 slots from, from read-only upstream sources:

  windowserver/group/wsgraphicdrawer_nonnga.mmp  (nonnga/graphicdrawer, 7
      sources; UID 0x1000008D 0x10281920; DEFFILE GRAPHICDRAWER.DEF, dangling)
      + windowserver/group/wsgraphicdrawerlib.mmp (the client import library,
        same UID/DEFFILE -> same export set)
  exports from eabi/GRAPHICDRAWERU.DEF (105 EABI/Itanium-mangled slots)
      -> genuine/build/WSGRAPHICDRAWER.DLL

No QEMU: this is a build-path gate, so every check is a property of the image
bytes, of the intermediate ELF, or of the loader's own constants in
variant/e32load.cpp + variant/qemu_variant.h.

Rows:
  1  the 7 upstream sources compile unmodified (only substitute headers/stubs
     from genuine/providers/wsgd/imports/ are added);
  2  tools/e32read.py accepts the image and the UIDs/flags are the genuine MMP
     values (uid1 0x10000079 DLL, uid2 0x1000008D, uid3 0x10281920);
  3  the export directory holds one slot per eabi/GRAPHICDRAWERU.DEF line, IN
     ORDINAL ORDER, and each slot's code offset is the ELF symbol that .def line
     names -- i.e. the table is positioned like the real wsgraphicdrawer.dll;
  4  only the slots that a -fno-rtti build cannot emit are trapped (the four
     `_ZTI*` objects), each trap names its own ordinal, and the four `_ZTV*`
     vtables of the same block are real compiler output;
  5  WSERV.E32's wsgraphicdrawer import block carries 29 slots, every one of
     them an ordinal inside this image's export table, and every one of them
     lands on real code (never a trap);
  6  the file name is the one the loader derives from the import block name
     (`ResidentKeyFromImportName` -> "wsgraphicdrawer" -> WSGRAPHICDRAWER.DLL)
     and the image fits the loader's resident limits;
  7  the other two shipped .def files cannot be the export map: eabi/wsgdcovu.def
     is a different DLL (wsgdcov.dll, UID 0x10281E20) and
     bwins/WsGraphicDrawerSwitchU.def numbers 84 `call_vector_N` indices of the
     WINS GCE switch DLL.

Exit 0 = every row PASS.  Exit 1 = a row FAILED.  Exit 2 = rows PASS but a
loader-side property still BLOCKS the boot path (currently: e32load.cpp's
KPortDllNameMax=16 file-name buffer only fits an 11-character provider key, and
"wsgraphicdrawer" is 14), which is reported with its numbers instead of being
counted as a build failure.
"""
import argparse
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
REPO = PORT.parent
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
W = UP / "windowing" / "windowserver"
GEN = PORT / "genuine" / "providers" / "wsgd"
OBJ = GEN / "obj"
OUT = PORT / "genuine" / "build"
DLL = OUT / "WSGRAPHICDRAWER.DLL"
ELF = OBJ / "wsgraphicdrawer.elf"
TRAPS = OBJ / "wsgraphicdrawer_traps.json"
EXPORTS = OBJ / "wsgraphicdrawer_exports.json"
WSERV = OUT / "WSERV.E32"
BUILD = GEN / "build_wsgd.py"

DEF = W / "eabi" / "GRAPHICDRAWERU.DEF"
DEF_WSGDCOV = W / "eabi" / "wsgdcovu.def"
DEF_SWITCH = W / "bwins" / "WsGraphicDrawerSwitchU.def"
DEF_BWINS = W / "bwins" / "GRAPHICDRAWERU.DEF"
LOADER = PORT / "variant" / "e32load.cpp"
VARIANT_H = PORT / "variant" / "qemu_variant.h"

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb                              # noqa: E402  (parse_def)
from elf2e32 import build_import_section, pe2_dll_name  # noqa: E402

K_DLL_UID1 = 0x10000079
K_IMAGE_DLL = 0x00000001
K_IMAGE_HDR_FMT_V = 0x02000000
K_IMAGE_IMP_FMT_MASK = 0xF0000000
K_IMAGE_IMP_FMT_PE2 = 0x20000000
CODE_BASE = 0x400000
PROVIDER_KEY = "wsgraphicdrawer"
PROVIDER_FILE = "WSGRAPHICDRAWER.DLL"
WSERV_SLOTS = 29                      # the block this provider must satisfy

rows = []


def row(name, ok, detail=""):
    """ok True = PASS, False = FAIL, None = BLOCKED."""
    rows.append((ok, name, detail))
    mark = {True: "PASS", False: "FAIL", None: "BLOCKED"}[ok]
    print(f"  {mark:8} {name}" + (f": {detail}" if detail else ""))
    return ok


# --- image readers --------------------------------------------------------
def read_header(path):
    blob = path.read_bytes()
    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    code, data, _, _, _, bss = struct.unpack_from("<6i", blob, 48)
    exp_off, exp_n = struct.unpack_from("<II", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, data_off, imp_off, _, _ = struct.unpack_from("<5I", blob, 100)
    dllrefs, = struct.unpack_from("<i", blob, 84)
    return {
        "blob": blob, "size": len(blob), "uid1": uid1, "uid2": uid2,
        "uid3": uid3, "flags": flags, "code": code, "data": data, "bss": bss,
        "exp_off": exp_off, "exp_n": exp_n, "text_size": text_size,
        "code_off": code_off, "data_off": data_off, "imp_off": imp_off,
        "dllrefs": dllrefs,
    }


def export_table(h):
    return list(struct.unpack_from("<%dI" % h["exp_n"], h["blob"], h["exp_off"]))


def import_blocks(h):
    """[(provider name, count, [ordinals])], ordinals from the IAT."""
    blocks = []
    pos = 0
    for i in range(h["dllrefs"]):
        name_off, count = struct.unpack_from("<Ii", h["blob"],
                                             h["imp_off"] + 4 + 8 * i)
        name = h["blob"][h["imp_off"] + name_off:].split(b"\0", 1)[0].decode()
        ordinals = struct.unpack_from("<%dI" % count, h["blob"],
                                      h["code_off"] + h["text_size"] + 4 * pos)
        pos += count
        blocks.append((name, count, list(ordinals)))
    return blocks


def elf_symbols(path):
    """{name: value} from an ELF32-i386 symbol table."""
    blob = path.read_bytes()
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = value
    return result


def is_trap(h, target):
    """A generated trap stub is `push <ordinal>; jmp E32MissingExportTrap`.

    gcc picks the short form for small ordinals (`6a 31` = push $0x31) and the
    long form above 0x7f (`68 ...`), so both are decoded here.
    """
    start = h["code_off"] + target
    code = h["blob"][start:start + 8]
    if len(code) < 6:
        return False, -1
    if code[0] == 0x6A and code[2] == 0xE9:
        return True, code[1]
    if code[0] == 0x68 and code[5] == 0xE9:
        return True, struct.unpack_from("<I", code, 1)[0]
    return False, -1


def loader_constants():
    """KPortDllNameMax / KPortResident* / KResidentDataArena from the loader.

    The large-image-cap work changed KPortResidentDataMax from a decimal
    literal to `0x200000` and added KResidentDataArena = KPortResidentMax *
    0x80000, so the old decimal-only regex silently dropped the data cap.
    Evaluate the enum expressions in a seeded namespace so hex literals and
    macro-derived values resolve to the CURRENT loader constants.
    """
    src = re.sub(r"//.*", "", LOADER.read_text())
    variant_h = VARIANT_H.read_text()
    ns = {}
    m = re.search(r"KPortMaxResidents\s*=\s*(\d+)", variant_h)
    if m:
        ns["KPortMaxResidents"] = int(m.group(1))
    for name in ("KPortResidentMax", "KPortResidentImgMax",
                 "KPortResidentImgBig", "KPortResidentDataMax",
                 "KResidentDataArena", "KPortResidentExpMax",
                 "KPortDllNameMax"):
        m = re.search(rf"^\s*{name}\s*=\s*([^,\n]+),", src, re.M)
        if not m:
            continue
        try:
            ns[name] = eval(m.group(1).strip(), {}, ns)
        except NameError:
            pass  # depends on a macro outside the enum; not needed here
    found = dict(ns)
    keylen = re.search(r"KE32DllKeyLen\s*=\s*(\d+)", variant_h)
    found["KE32DllKeyLen"] = int(keylen.group(1)) if keylen else 0
    # Mirror ResidentKeyFromImportName + the "\\KEY.DLL" builder in ResidentLoad.
    name = pe2_dll_name(PROVIDER_KEY).decode("utf-8", "replace").rstrip("\0")
    key = re.match(r"[^.{[]*", name.lower()).group(0)
    name_max = found.get("KPortDllNameMax", 0)
    # e32load.cpp: `for (; aKey[k] && n < KPortDllNameMax - 4; ++k)` with n
    # already holding the leading '\\', so only KPortDllNameMax-5 key characters
    # are copied before it bails out with KErrArgument.
    n, k = 1, 0
    while k < len(key) and n < name_max - 4:
        n += 1
        k += 1
    found["key"] = key
    found["import_name"] = name
    found["file_name"] = key.upper() + ".DLL"
    found["key_capacity"] = k               # characters that actually fit
    return found


# --- rows ----------------------------------------------------------------
def check_build(no_build):
    if no_build:
        row("build skipped (--no-build); artefacts present",
            DLL.exists() and ELF.exists(), str(DLL))
        return
    r = subprocess.run([sys.executable, str(BUILD)], capture_output=True,
                       text=True, cwd=PORT)
    tail = (r.stdout or "").strip().splitlines()
    row("genuine/providers/wsgd/build_wsgd.py builds the provider",
        r.returncode == 0 and DLL.exists(),
        tail[-1] if tail else (r.stderr or "").strip()[:200])
    if r.returncode:
        print(r.stdout)
        print(r.stderr)


def check_image():
    h = read_header(DLL)
    row("UIDs are the genuine COMBO/wsgraphicdrawer ones",
        (h["uid1"], h["uid2"], h["uid3"]) == (K_DLL_UID1, 0x1000008D, 0x10281920),
        " ".join(f"{u:#010x}" for u in (h["uid1"], h["uid2"], h["uid3"])))
    row("header is V-format PE2 with the DLL flag",
        (h["flags"] & 0x0F000000) == K_IMAGE_HDR_FMT_V
        and (h["flags"] & K_IMAGE_IMP_FMT_MASK) == K_IMAGE_IMP_FMT_PE2
        and (h["flags"] & K_IMAGE_DLL) != 0,
        f"flags={h['flags']:#010x}")
    r = subprocess.run([sys.executable, str(PORT / "tools" / "e32read.py"),
                        str(DLL)], capture_output=True, text=True)
    row("tools/e32read.py accepts the image (CRC/UID/relocs/imports)",
        r.returncode == 0, (r.stdout or r.stderr).strip().splitlines()[0])
    return h


def check_exports(h):
    exports = gb.parse_def(DEF)
    table = export_table(h)
    row("export directory has one slot per eabi/GRAPHICDRAWERU.DEF line",
        h["exp_n"] == len(exports) == 105,
        f"{h['exp_n']} slots, {len(exports)} .def lines")

    symbols = elf_symbols(ELF)
    off_by_name = {n: v - CODE_BASE for n, v in symbols.items()}
    bad = []
    for (ordinal, name), target in zip(exports, table):
        if off_by_name.get(name) != target:
            bad.append((ordinal, name))
    row("every slot's code offset IS the ELF symbol that .def line names "
        "(ordinal-by-position)", not bad,
        f"{len(exports) - len(bad)}/{len(exports)} match"
        + (f"; first mismatch {bad[0][0]} {bad[0][1]}" if bad else ""))

    traps = [t["ordinal"] for t in
             json.loads(TRAPS.read_text())["trapped"]] if TRAPS.exists() else []
    row("only the -fno-rtti typeinfo slots are trapped",
        sorted(traps) == [49, 50, 99, 100],
        ", ".join(str(t) for t in sorted(traps)) or "none")

    trap_ok = True
    for ordinal in traps:
        name = dict(exports)[ordinal]
        ok, encoded = is_trap(h, off_by_name[name])
        trap_ok = trap_ok and ok and encoded == ordinal and name.startswith("_ZTI")
    row("each trap encodes its own ordinal and only _ZTI slots trap",
        trap_ok, "push <ordinal>; jmp E32MissingExportTrap")

    vtables = [n for _, n in exports if n.startswith("_ZTV")]
    row("the four _ZTV* vtables are real compiler output, not traps",
        len(vtables) == 4 and not any(is_trap(h, off_by_name[v])[0]
                                      for v in vtables),
        f"{len(vtables)} vtables")
    return exports, off_by_name


def check_wserv_contract(h, exports, off_by_name):
    if not WSERV.exists():
        row("WSERV.E32 present to state the import contract",
            False, str(WSERV))
        return
    w = read_header(WSERV)
    blocks = import_blocks(w)
    match = [b for b in blocks if b[0].lower().startswith(PROVIDER_KEY)]
    if not match:
        row(f"WSERV.E32 imports from {PROVIDER_FILE}",
            False, ", ".join(b[0] for b in blocks))
        return
    name, count, ordinals = match[0]
    row(f"WSERV.E32's {name!r} block carries {WSERV_SLOTS} slots",
        count == WSERV_SLOTS, f"{count} slots")

    names = dict(exports)
    out_of_range = [o for o in ordinals if not 1 <= o <= h["exp_n"]]
    row("every imported ordinal is inside this image's export table",
        not out_of_range, f"max ordinal {max(ordinals)} of {h['exp_n']}")

    trapped = []
    for ordinal in ordinals:
        if ordinal in out_of_range:
            continue
        target = export_table(h)[ordinal - 1]
        if is_trap(h, target)[0]:
            trapped.append(ordinal)
    row("every imported ordinal lands on real code, never a trap",
        not trapped, ", ".join(str(t) for t in trapped) or
        f"{len(ordinals)} slots resolve")
    row("no imported ordinal is one of the _ZTI slots",
        not set(ordinals) & {49, 50, 99, 100}, "")

    print("       WSERV wsgraphicdrawer slots, by genuine ordinal:")
    for ordinal in ordinals:
        if 1 <= ordinal <= len(exports):
            print(f"         {ordinal:3d}  {names[ordinal]}")


def check_loader_contract(h):
    lc = loader_constants()
    row("file name is the one ResidentKeyFromImportName derives",
        lc["import_name"] == "wsgraphicdrawer.dll"
        and lc["key"] == PROVIDER_KEY and lc["file_name"] == PROVIDER_FILE
        and DLL.name == PROVIDER_FILE,
        f"{lc['import_name']} -> key {lc['key']!r} -> {lc['file_name']}")
    row("the key fits the loader's KE32DllKeyLen key array",
        len(lc["key"]) < lc.get("KE32DllKeyLen", 0),
        f"{len(lc['key'])} chars + NUL into KE32DllKeyLen="
        f"{lc.get('KE32DllKeyLen')}")
    fits = (h["size"] <= lc.get("KPortResidentImgMax", 0)
            and h["exp_n"] <= lc.get("KPortResidentExpMax", 0)
            and h["data"] + h["bss"] <= lc.get("KPortResidentDataMax", 0))
    row("image fits the loader's resident limits",
        fits, f"{h['size']} B image (max {lc.get('KPortResidentImgMax')}), "
        f"{h['exp_n']} exports (max {lc.get('KPortResidentExpMax')}), "
        f"{h['data'] + h['bss']} B data+bss (max {lc.get('KPortResidentDataMax')})")
    # BLOCKED, not FAILED: the buffer lives in variant/e32load.cpp (chunk 1).
    name_max = lc.get("KPortDllNameMax", 0)
    ok = lc["key_capacity"] >= len(lc["key"]) and \
        len(lc["file_name"]) + 1 <= name_max
    row("loader's DLL-name buffer can hold this key",
        True if ok else None,
        f"KPortDllNameMax={name_max} copies {lc['key_capacity']} of "
        f"{len(lc['key'])} key chars; {lc['file_name']} needs "
        f"{len(lc['file_name']) + 1} bytes"
        + ("" if ok else " -> ResidentLoad returns KErrArgument "
                          "(chunk-1 fix: KPortDllNameMax >= "
                          f"{max(len(lc['file_name']) + 1, len(lc['key']) + 5)})"))



def wserv_ordinals():
    """The ordinals WSERV.E32 imports from this provider, in IAT order."""
    if not WSERV.exists():
        return []
    blocks = import_blocks(read_header(WSERV))
    match = [b for b in blocks if b[0].lower().startswith(PROVIDER_KEY)]
    return match[0][2] if match else []


def check_other_defs():
    cov = gb.parse_def(DEF_WSGDCOV)
    switch = gb.parse_def(DEF_SWITCH)
    eabi = gb.parse_def(DEF)
    row("eabi/wsgdcovu.def is a different DLL, not this export map",
        len(cov) == 8 and all(n.startswith("_ZN13CWsGdCoverage") for _, n in cov)
        and len(cov) != len(eabi),
        f"{len(cov)} exports, all CWsGdCoverage (wsgdcov.dll UID 0x10281E20)")
    vectors = [n for _, n in switch]
    row("bwins/WsGraphicDrawerSwitchU.def is the WINS switch stub, not an "
        "EABI export map",
        len(vectors) == 84 and all(re.fullmatch(r"call_vector_\d+", n)
                                   for n in vectors),
        f"{len(vectors)} call_vector slots vs {len(eabi)} EABI symbols; "
        f"its ordering follows bwins/GRAPHICDRAWERU.DEF (MSVC mangling)")

    # Ordinal N of the switch DLL is the Nth line of bwins/GRAPHICDRAWERU.DEF,
    # whose trailing comment is the demangled signature.  Compare, for the
    # ordinals WSERV actually imports, whether the two orderings would bind the
    # same function.  They do not: the MSVC list is a different (82..84 entry)
    # sorted set, so every slot would land on the wrong drawer method.
    bwins = {}
    for lineno, line in enumerate(DEF_BWINS.read_text(errors="replace").splitlines(), 1):
        code, _, comment = line.partition(";")
        m = re.search(r"@\s*(\d+)\s+NONAME", code)
        if m and comment.strip():
            bwins[int(m.group(1))] = comment.strip()
    demangled = subprocess.run(["c++filt"] + [n for _, n in eabi],
                               capture_output=True, text=True).stdout.splitlines()
    eabi_sig = {o: d for (o, _), d in zip(eabi, demangled)}
    wserv = wserv_ordinals()
    agree = [o for o in wserv if bwins.get(o) == eabi_sig.get(o)]
    row("none of WSERV's imported ordinals means the same function under the "
        "bwins/switch ordering",
        bool(wserv) and not agree,
        f"{len(agree)}/{len(wserv)} agree; e.g. @58 is "
        f"{eabi_sig.get(58)!r} in EABI but {bwins.get(58)!r} in bwins")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="validate the existing image/ELF without rebuilding")
    args = ap.parse_args()

    print("== r1_genuine_wsgd_provider_test: genuine WSGRAPHICDRAWER.DLL ==")
    print("-- build")
    check_build(args.no_build)
    if not DLL.exists():
        print("\nno image to inspect")
        return 1
    print("-- WSGRAPHICDRAWER.DLL (genuine nonnga/graphicdrawer unit)")
    h = check_image()
    exports, off_by_name = check_exports(h)
    print("-- export map provenance")
    check_other_defs()
    print("-- WSERV import contract (29 slots)")
    check_wserv_contract(h, exports, off_by_name)
    print("-- loader contract")
    check_loader_contract(h)

    failed = [r for r in rows if r[0] is False]
    blocked = [r for r in rows if r[0] is None]
    passed = [r for r in rows if r[0] is True]
    print(f"\n{len(passed)} PASS, {len(failed)} FAIL, {len(blocked)} BLOCKED")
    for _, name, detail in blocked:
        print(f"  BLOCKED {name}: {detail}")
    if failed:
        return 1
    return 2 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
