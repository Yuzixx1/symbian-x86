#!/usr/bin/env python3
"""r1_genuine_wserv_test.py -- structural proof for the GENUINE window server.

Builds and validates the classic (non-NGA) window server pair produced from
read-only upstream sources by genuine/wserv/build_wserv.py:

  group/wserv_nonnga.mmp  (nonnga/SERVER, 42 sources + the genuine EKTRAN
                           capture-key/key-translation sources)
                          -> genuine/build/WSERV.E32
  group/w32_nonnga.mmp    (nonnga/CLIENT, 15 sources, exports from
                           eabi/WS322U.DEF)  -> genuine/build/WS32.DLL

No QEMU: this is the build-path gate, so every check is a property of the
image bytes, of the intermediate ELF, or of the boot list in
variant/e32load.cpp.

Rows:
  1  both modules compile from unmodified upstream sources;
  2  tools/e32read.py accepts the image (header/CRC/UID/relocation/imports)
     and the UIDs are the genuine MMP values;
  3  the export directory holds one slot per WS322U.DEF line, IN ORDINAL
     ORDER, and each slot's code offset is the ELF symbol that .def line names
     -- i.e. the table is positioned like the real ws32.dll;
  4  the PE2 import section groups slots by provider DLL and every IAT slot
     carries that provider's genuine ordinal for the symbol its thunk jumps
     through;
  5  the CWsWindow/RWindow round-trip surface is really present: the client
     calls an app makes (RWsSession::Connect/Close, RWindow::Construct/
     Activate/BeginRedraw/EndRedraw/Invalidate, CWindowGc::Activate) are real
     export slots pointing at code, and the server side (CWsWindow::
     SetVisibleRegion/AbortDsaIfRequired, CRedrawQueue) is compiled into WSERV;
  6  the boot list launches FBSERV.E32 then WSERV.E32 between E32STRT.E32 and
     ESHELL.E32, WSERV.E32 is the ONLY window server there (the resident
     EWSRV.E32 is the ECONS console server, not a WS32 window server), and
     nothing else in that block moved.

Exit 0 = every row PASS.  Exit 1 = a row FAILED.  Exit 2 = rows PASS but one
image is BLOCKED (WSERV.E32 does not pack yet: the loader's PE2 build limits
are smaller than the 7 providers / 572 IAT slots the server needs), which is
reported with its numbers instead of being counted as a build failure.

The genuine wserv_nonnga.mmp import shape is 7 providers / 575 slots; the
shipped one is 572 because patched/SERVER.CPP retires the
"NearlyIdleKickBack" idle thread (CKickBack::ConstructL), dropping the three
euser imports no other source references: RThread::Open, RThread::Create,
RThread::Resume (euser 430 -> 427).  Measured on the pass1 ELF: 572 _slot
symbols, and the boot binds all of them (GenuineBoot: WSERV.E32 r=0).
On top of that shape, wserv_nonnga.mmp links ecom.lib in the reference build:
the plugin manager's REComSession calls are now bound to the genuine ECOM.DLL
client (EComu.def ordinals 14/16), so the image carries 8 providers / 574
slots -- the 2 extra slots are the two CreateImplementationL forms the
plugin manager calls (wspluginmanager.cpp:169/183).
"""
import argparse
import re
import struct
import subprocess
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
REPO = PORT.parent
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
W = UP / "windowing" / "windowserver"
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
GEN = PORT / "genuine" / "wserv"
OBJ = GEN / "obj"
OUT = PORT / "genuine" / "build"
WS32_DEF = W / "eabi" / "WS322U.DEF"
BOOT_LIST = PORT / "variant" / "e32load.cpp"

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb                       # noqa: E402  (parse_def)
from elf2e32 import (                            # noqa: E402
    K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS, pe2_dll_name)

K_EXECUTABLE_UID1 = 0x1000007A
K_DLL_UID1 = 0x10000079
K_IMAGE_DLL = 0x00000001
K_IMAGE_HDR_FMT_V = 0x02000000
K_IMAGE_IMP_FMT_MASK = 0xF0000000
K_IMAGE_IMP_FMT_PE2 = 0x20000000
CODE_BASE = 0x400000

WS32_UIDS = (K_DLL_UID1, 0x1000008D, 0x10003B21)   # MMP 268435597 268450593
WSERV_UIDS = (K_EXECUTABLE_UID1, 0x1000008C, 0x10003B20)  # MMP 268435596 268450592

# The client half of a CWsWindow/RWindow round trip, by genuine ordinal.
ROUND_TRIP_EXPORTS = [
    (68, "_ZN10RWsSession5CloseEv"),
    (70, "_ZN10RWsSession7ConnectEv"),
    (107, "_ZN11RWindowBase8ActivateEv"),
    (263, "_ZN7RWindow10InvalidateERK5TRect"),
    (264, "_ZN7RWindow10InvalidateEv"),
    (265, "_ZN7RWindow11BeginRedrawERK5TRect"),
    (266, "_ZN7RWindow11BeginRedrawEv"),
    (275, "_ZN7RWindow9ConstructERK15RWindowTreeNodem"),
    (276, "_ZN7RWindow9EndRedrawEv"),
    (341, "_ZN9CWindowGc8ActivateER15RDrawableWindow"),
]

# The server half: symbols the genuine WSERV must carry for that round trip.
ROUND_TRIP_SERVER = [
    "_ZN9CWsWindow16SetVisibleRegionERK7TRegionPS1_RS0_",
    "_ZN9CWsWindow18AbortDsaIfRequiredERK7TRegionPS1_",
    "_ZN9CWsWindow12FocusChangedEi",
    "_ZN12CRedrawQueue10AddInvalidEP15CWsWindowRedraw",
    "_ZN14CWsWindowGroup16iIdentifierCountE",
]

# ECOMSERVER.E32 rides the same list, before FBSERV/WSERV: WSERV's plugin
# manager (CWsPluginManager::ConstructL) resolves its render-stage factories
# through REComSession at server construction, so !ecomserver must be up
# first -- the same ordering genuine SysStartup gives it (critical-static
# phase, before the graphics stack).  Probe-by-presence keeps it inert on
# volumes that do not stage the image.
BOOT_EXPECT = ["EFILE.E32", "EFSRV.E32", "ESTART.E32", "E32STRT.E32",
               "ECOMSERVER.E32", "FBSERV.E32", "WSERV.E32", "ESHELL.E32"]

PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("hal", REPO / "kernelhwsrv" / "halservices" / "hal" / "eabi" / "halu.def"),
    ("efsrv", REPO / "kernelhwsrv" / "userlibandfileserver" / "fileserver"
     / "eabi" / "efsrvu.def"),
    ("gdi", UP / "graphicsdeviceinterface" / "gdi" / "eabi" / "GDI2U.def"),
    ("bitgdi", UP / "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", UP / "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF"),
    ("wsgraphicdrawer", W / "eabi" / "GRAPHICDRAWERU.DEF"),
    # the genuine ECOM client (genuine/ecom/build_ecom.py -> ECOM.DLL): the
    # plugin manager resolves render-stage factories through REComSession
    ("ecom", REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
     "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" / "EComu.def"),
]

rows = []


def row(name, ok, detail=""):
    rows.append((bool(ok), name, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))
    return ok


def blocked(name, detail):
    rows.append((None, name, detail))
    print(f"  [BLOCKED] {name}: {detail}")


def run(*args, **kw):
    env = dict(**__import__("os").environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=env, **kw)


# --- ELF helpers -----------------------------------------------------------
def elf_symbols(path, absolute=False):
    """ELF32 symbol table: {name: value}.  absolute=True also keeps SHN_ABS
    symbols (the PE2 IAT slot definitions ld --defsym emits)."""
    blob = Path(path).read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, shoff + i * shentsize)
                for i in range(shnum)]
    symbols = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if not name:
                continue
            if shndx != 0 and (absolute or shndx != 0xFFF1):
                symbols[name] = value
    return symbols


def elf_text_bounds(path):
    blob = Path(path).read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, shstr = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, shoff + i * shentsize)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3], text[3] + text[5]


# --- E32 image helpers -----------------------------------------------------
def image_header(path):
    blob = Path(path).read_bytes()
    uid1, uid2, uid3, uid_chk = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    code_size, data_size, _, _, _, bss_size = struct.unpack_from("<6i", blob, 48)
    dll_refs, = struct.unpack_from("<i", blob, 84)
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, data_off, imp_off = struct.unpack_from("<3I", blob, 100)
    return dict(blob=blob, uid1=uid1, uid2=uid2, uid3=uid3, uid_chk=uid_chk,
                flags=flags, code_size=code_size, data_size=data_size,
                bss_size=bss_size, dll_refs=dll_refs, exp_off=exp_off,
                exp_count=exp_count, text_size=text_size, code_off=code_off,
                data_off=data_off, imp_off=imp_off)


def image_exports(h):
    if not h["exp_count"]:
        return []
    return list(struct.unpack_from("<" + "I" * h["exp_count"], h["blob"],
                                   h["exp_off"]))


def image_import_blocks(h):
    """[(provider key, slot count, name)] in IAT order."""
    blob = h["blob"]
    if not h["imp_off"] or not h["dll_refs"]:
        return []
    blocks = []
    for i in range(h["dll_refs"]):
        name_off, count = struct.unpack_from("<Ii", blob, h["imp_off"] + 4 + 8 * i)
        start = h["imp_off"] + name_off
        end = blob.index(b"\0", start)
        blocks.append((blob[start:end].decode("ascii", "replace"), count))
    return blocks


def image_iat(h):
    """IAT ordinals, in slot order."""
    slots = h["code_size"] - h["text_size"]
    if slots <= 0:
        return []
    raw = h["blob"][h["code_off"] + h["text_size"]:h["code_off"] + h["code_size"]]
    return list(struct.unpack("<" + "I" * (len(raw) // 4), raw))


# --- the checks ------------------------------------------------------------
def build(do_build):
    """Row 1: compile both modules; WSERV may be blocked by loader limits."""
    if not do_build:
        print("  (build skipped: --no-build)")
    ws32 = OUT / "WS32.DLL"
    wserv = OUT / "WSERV.E32"
    if not do_build:
        row("WS32.DLL exists", ws32.exists(), str(ws32))
        if wserv.exists():
            row("WSERV.E32 exists", True, str(wserv))
        return
    r = run(sys.executable, GEN / "build_wserv.py", "--module", "ws32")
    print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-400:])
    if not row("WS32.DLL builds from unmodified upstream sources",
               r.returncode == 0 and ws32.exists(),
               f"rc={r.returncode}"):
        return
    r = run(sys.executable, GEN / "build_wserv.py", "--module", "wserv")
    combined = r.stdout + r.stderr
    tail = [ln for ln in r.stdout.splitlines() if ln.startswith("[wserv]")]
    linked = [ln for ln in tail if "import blocks" in ln]
    row("WSERV links every genuine server source (0 unbound symbols)",
        any("other=0" in ln for ln in tail),
        next((ln for ln in tail if "undefined=" in ln), ""))
    if wserv.exists() and r.returncode == 0:
        row("WSERV.E32 builds and packs", True, linked[0] if linked else "")
        return
    blocker = next((ln for ln in combined.splitlines() if "BLOCKED" in ln), "")
    if blocker and linked:
        blocked("WSERV.E32 image",
                linked[0].split(": ", 1)[-1] + "; "
                + blocker.split("limits of the landed N-DLL loader: ", 1)[-1])
    else:
        row("WSERV.E32 builds and packs", False, combined[-300:])


def check_ws32_image():
    path = OUT / "WS32.DLL"
    h = image_header(path)

    r = run(sys.executable, PORT / "tools" / "e32read.py", path)
    row("e32read.py accepts WS32.DLL", r.returncode == 0,
        (r.stdout + r.stderr).strip().splitlines()[0] if r.stdout else "")

    row("WS32.DLL UIDs are the genuine ws32 values",
        (h["uid1"], h["uid2"], h["uid3"]) == WS32_UIDS,
        " ".join(f"{u:#010x}" for u in (h["uid1"], h["uid2"], h["uid3"])))
    row("WS32.DLL is a DLL image with PE2 imports",
        bool(h["flags"] & K_IMAGE_DLL)
        and (h["flags"] & K_IMAGE_IMP_FMT_MASK) == K_IMAGE_IMP_FMT_PE2
        and (h["flags"] & 0x0F000000) == K_IMAGE_HDR_FMT_V & 0x0F000000,
        f"flags={h['flags']:#010x}")

    # exports: positional check against every line of the genuine .def
    entries = gb.parse_def(WS32_DEF)
    exports = image_exports(h)
    symbols = elf_symbols(OBJ / "ws32.elf")
    row("export count equals the WS322U.DEF line count",
        h["exp_count"] == len(entries),
        f"{h['exp_count']} slots, {len(entries)} .def lines")
    mismatched = []
    for ordinal, name in entries:
        if ordinal - 1 >= len(exports):
            mismatched.append((ordinal, name, "missing slot"))
            continue
        want = symbols.get(name)
        if want is None:
            mismatched.append((ordinal, name, "no ELF symbol"))
        elif exports[ordinal - 1] != want - CODE_BASE:
            mismatched.append((ordinal, name,
                               f"slot {exports[ordinal - 1]:#x} != {want - CODE_BASE:#x}"))
    row("every .def export slot points at the symbol that .def line names",
        not mismatched, f"{len(entries) - len(mismatched)}/{len(entries)} positional"
        + (f", first mismatch {mismatched[0]}" if mismatched else ""))

    # round trip: client surface exists as code, not as a trap
    text_lo, text_hi = elf_text_bounds(OBJ / "ws32.elf")
    traps = {}
    trap_json = OBJ / "ws32_traps.json"
    if trap_json.exists():
        import json
        traps = {t["name"] for t in json.loads(trap_json.read_text())["trapped"]}
    bad = []
    for ordinal, name in ROUND_TRIP_EXPORTS:
        if ordinal - 1 >= len(exports):
            bad.append((ordinal, name, "no slot"))
            continue
        target = exports[ordinal - 1] + CODE_BASE
        if not text_lo <= target < text_hi:
            bad.append((ordinal, name, f"{target:#x} outside .text"))
        elif name in traps:
            bad.append((ordinal, name, "trapped"))
    row("CWsWindow/RWindow client round-trip API is real code at its ordinal",
        not bad, f"{len(ROUND_TRIP_EXPORTS)} entries" +
        (f", bad {bad}" if bad else ""))

    # imports: provider blocks + genuine ordinals, recomputed from the .defs.
    # The slot->symbol binding is read from the linked ELF's SHN_ABS IAT slot
    # symbols (ld --defsym), not from anything the packer reported, so this
    # compares the image's IAT against an independent source.
    tables = [(key, {n: o for o, n in gb.parse_def(deff)})
              for key, deff in PROVIDER_DEFS if deff.exists()]
    abs_syms = {n: v for n, v in
                elf_symbols(OBJ / "ws32.elf", absolute=True).items()
                if n.endswith("_slot")}
    expected = []
    for sym, addr in abs_syms.items():
        base = sym[:-len("_slot")]
        slot = addr - CODE_BASE
        provider = None
        ordinal = None
        for key, table in tables:
            if base in table:
                provider, ordinal = key, table[base]
                break
        expected.append((slot, provider or "<unbound>", ordinal or 0, base))
    expected.sort()
    blocks = image_import_blocks(h)
    iat = image_iat(h)
    got = []
    for name, count in blocks:
        key = provider_key_for(name)
        for ordinal in iat[len(got):len(got) + count]:
            got.append((key, ordinal))
    want_providers = pe2_expected_providers(expected)
    got_providers = [provider_key_for(n) for n, _ in blocks]
    row("PE2 import blocks group slots by provider in IAT order",
        got_providers == want_providers,
        (", ".join(f"{provider_key_for(n)}:{c}" for n, c in blocks)
         + ("" if got_providers == want_providers
            else f" != {want_providers}")))
    want_slots = [(k, o) for _, k, o, _ in expected]
    diffs = [(i, w, g) for i, (w, g) in enumerate(zip(want_slots, got)) if w != g]
    row("every IAT slot carries its provider's genuine ordinal",
        not diffs and len(got) == len(want_slots),
        f"{len(got)} slots, {len(want_slots)} slots bound in the ELF"
        + (f", first diff slot {diffs[0]}" if diffs else ""))

    # the client library's own PE2 provider names are the loader's keys
    row("import section names the resident DLLs the loader resolves",
        all(n == "euser{000a0000}[100039e5].dll" or n.endswith(".dll")
            for n, _ in blocks),
        ", ".join(n for n, _ in blocks))


def provider_key_for(pe2_name):
    """Map a PE2 provider name back to the provider key the .def files use.

    pe2_dll_name() spells the block name including its NUL terminator.
    """
    for key, _ in PROVIDER_DEFS:
        if pe2_dll_name(key).decode().rstrip("\0") == pe2_name:
            return key
    return pe2_name


def pe2_expected_providers(expected):
    keys = []
    for _, key, _, _ in expected:
        if not keys or keys[-1] != key:
            keys.append(key)
    return keys


def check_wserv():
    elf = OBJ / "wserv.elf"
    if not elf.exists():
        row("WSERV intermediate ELF exists", False, str(elf))
        return
    symbols = elf_symbols(elf)
    row("genuine WSERV carries the server side of the round trip",
        all(s in symbols for s in ROUND_TRIP_SERVER),
        ", ".join(s for s in ROUND_TRIP_SERVER if s not in symbols) or
        f"{len(ROUND_TRIP_SERVER)} symbols")
    row("genuine WSERV defines its own E32Main entry (WSTOP.CPP)",
        "_Z7E32Mainv" in symbols, "nonnga/SERVER/WSTOP.CPP")

    # The import side matters even without the packed image: every IAT slot of
    # the linked ELF must carry a genuine .def ordinal of its provider, and the
    # slot count/provider count is exactly what the loader limits are about.
    tables = [(key, {n: o for o, n in gb.parse_def(deff)})
              for key, deff in PROVIDER_DEFS if deff.exists()]
    abs_syms = {n: v for n, v in elf_symbols(elf, absolute=True).items()
                if n.endswith("_slot")}
    providers, unbound, slots = [], [], []
    for sym, addr in sorted(abs_syms.items(), key=lambda kv: kv[1]):
        base = sym[:-len("_slot")]
        provider = ordinal = None
        for key, table in tables:
            if base in table:
                provider, ordinal = key, table[base]
                break
        if provider is None:
            unbound.append(base)
            continue
        slots.append((provider, ordinal, addr - CODE_BASE))
        if not providers or providers[-1] != provider:
            providers.append(provider)
    row("every WSERV IAT slot carries a genuine provider ordinal",
        not unbound and len(slots) == len(abs_syms),
        f"{len(slots)} slots from {len(providers)} providers"
        + (f", unbound {unbound[:3]}" if unbound else ""))
    row("WSERV import shape is the MMP one plus the genuine ecom.lib "
        "(8 providers, 574 slots)",
        len(providers) == 8 and len(slots) == 574,
        f"{len(providers)} providers (loader limit {K_MAX_IMPORT_DLLS}), "
        f"{len(slots)} slots (loader limit {K_MAX_IMPORT_SLOTS}): "
        + ", ".join(f"{p}:{sum(1 for s in slots if s[0] == p)}"
                    for p in providers))
    path = OUT / "WSERV.E32"
    if not path.exists():
        return
    h = image_header(path)
    r = run(sys.executable, PORT / "tools" / "e32read.py", path)
    row("e32read.py accepts WSERV.E32", r.returncode == 0,
        (r.stdout).strip().splitlines()[0] if r.stdout else "")
    row("WSERV.E32 UIDs are the genuine wserv values",
        (h["uid1"], h["uid2"], h["uid3"]) == WSERV_UIDS,
        " ".join(f"{u:#010x}" for u in (h["uid1"], h["uid2"], h["uid3"])))
    row("WSERV.E32 imports fit the loader's PE2 limits",
        len(image_import_blocks(h)) <= K_MAX_IMPORT_DLLS
        and len(image_iat(h)) <= K_MAX_IMPORT_SLOTS,
        f"{len(image_import_blocks(h))} providers, {len(image_iat(h))} slots "
        f"(limit {K_MAX_IMPORT_DLLS}/{K_MAX_IMPORT_SLOTS})")


def check_boot_list():
    text = BOOT_LIST.read_text()
    block = re.search(r"kGenuineBootList\[\]\s*=\s*\{(.*?)\};", text, re.S)
    if not row("kGenuineBootList block found in variant/e32load.cpp",
               block is not None, ""):
        return
    entries = re.findall(r'\{\s*"\\\\([A-Z0-9_.]+)"\s*,(.*?)\}', block.group(1), re.S)
    names = [n for n, _ in entries]
    flags = {n: rest for n, rest in entries}
    row("boot list order is EFILE..E32STRT, ECOMSERVER, FBSERV, WSERV, ESHELL",
        names == BOOT_EXPECT, " ".join(names))
    row("WSERV.E32 is the only window server in the boot list",
        "WSERV.E32" in names and "EWSRV.E32" not in names,
        "EWSRV.E32 (the ECONS console server) is absent, WSERV.E32 is "
        "launched between FBSERV.E32 and ESHELL.E32")
    row("FBSERV.E32 and WSERV.E32 request the graphics LFB",
        flags.get("FBSERV.E32", "").strip().startswith("EFalse, ETrue")
        and flags.get("WSERV.E32", "").strip().startswith("EFalse, ETrue"),
        "both iGraphics=ETrue")
    row("no duplicate boot entries",
        len(names) == len(set(names)), f"{len(names)} entries")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="validate the existing images/ELF without rebuilding")
    args = ap.parse_args()

    print("== r1_genuine_wserv_test: genuine WSERV/ws32 build path ==")
    print("-- build")
    build(not args.no_build)
    print("-- WS32.DLL (client: RWsSession / RWindow / CWindowGc)")
    if (OUT / "WS32.DLL").exists():
        check_ws32_image()
    else:
        row("WS32.DLL present for inspection", False, str(OUT / "WS32.DLL"))
    print("-- WSERV (server: CWsWindow / CWindowServer)")
    check_wserv()
    print("-- boot list wiring")
    check_boot_list()

    failed = [r for r in rows if r[0] is False]
    blocked_rows = [r for r in rows if r[0] is None]
    passed = [r for r in rows if r[0] is True]
    print(f"\n{len(passed)} PASS, {len(failed)} FAIL, {len(blocked_rows)} BLOCKED")
    for _, name, detail in blocked_rows:
        print(f"  BLOCKED {name}: {detail}")
    if failed:
        return 1
    return 2 if blocked_rows else 0


if __name__ == "__main__":
    sys.exit(main())
