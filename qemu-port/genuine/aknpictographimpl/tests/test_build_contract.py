#!/usr/bin/env python3
"""test_build_contract.py -- build contract for genuine AKNPICTOGRAPHIMPL.DLL.

Narrow on purpose: it asserts the invariants that make this image *genuine*
rather than merely well-formed, and nothing else.

  1. genuine/aknpictographimpl/build_aknpictographimpl.py builds clean and
     tools/e32read.py accepts the result.
  2. Provenance: the build's source list, UID line and LIBRARY list agree with
     group/AknPictographImpl.mmp in the read-only upstream tree -- all seven
     SOURCEs compiled, none added, none dropped.
  3. E32 header identity: UID1 KDynamicLibraryUidValue, UID2 0x101F8611,
     UID3 0x00000000 (the MMP's "UID 0x101F8611 0x00000000"), matching UID
     checksum, valid header CRC, KImageDll, x86, EPOC signature.
  4. Export table: exactly the ONE entry of EABI/AknPictographImplU.DEF,
     ordinal 1, and the target is the *compiled function*
     PictographDrawerFactoryFunctionL -- a FUNC in the linked ELF at exactly
     that code offset.  No stub, no trap, no synthesized slot may appear.
  5. Import blocks: one PE2 block per provider the image binds (euser, fbscli,
     cone, gdi, bitgdi), each naming the resident provider image that exists,
     and each IAT slot carrying the ordinal the provider's genuine EABI .def
     gives that symbol.  An ordinal marked ABSENT in a def may not be
     imported.
  6. The documented ACTIVITYMANAGER fallback is exactly the two
     CUserActivityManager call sites, recorded in
     obj/aknpictographimpl_stubs.json, neither exported, and neither present in
     any provider def -- i.e. a genuine absence, not a name this chunk invented.
  7. No pictograph art: the chunk carries no bitmap/resource payload of its own
     and the image has no data or bss content, so every glyph comes from the
     genuine resource MBMs at run time (or the load fails closed).

Usage (from qemu-port/):
  python3 genuine/aknpictographimpl/tests/test_build_contract.py
Exit 0 = PASS.
"""
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent      # genuine/aknpictographimpl/tests
CHUNK = HERE.parent                         # genuine/aknpictographimpl
PORT = CHUNK.parent.parent                  # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = REPO / "upstream-symbian"
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
PICTO = UP / "oss.FCL.sf.mw.uiresources" / "pictographs" / "AknPictograph"
CLASSICUI = UP / "oss.FCL.sf.mw.classicui"
GRAPH = UP / "oss.FCL.sf.os.graphics"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb                                    # noqa: E402
from elf2e32 import pe2_dll_name                              # noqa: E402
from mke32 import (crc32_symbian, uid_checksum,               # noqa: E402
                   KImageCrcInitialiser, KDynamicLibraryUidValue)

IMAGE = PORT / "genuine" / "build" / "AKNPICTOGRAPHIMPL.DLL"
ELF = CHUNK / "obj" / "aknpictographimpl.elf"
MMP = PICTO / "group" / "AknPictographImpl.mmp"
DEF = PICTO / "EABI" / "AknPictographImplU.DEF"
EUSER_DEF = EKA / "bx86gcc" / "euseru.def"
EUSER_IMAGE = PORT / "EUSER.DLL"

CODE_BASE = 0x400000
UID2, UID3 = 0x101F8611, 0x00000000          # group/AknPictographImpl.mmp
EXPORT = ("_Z32PictographDrawerFactoryFunctionLR30"
          "MAknPictographAnimatorCallBack")

# The MMP's seven SOURCEs, in MMP order.  Compiled exactly, none added.
MMP_SOURCES = ["AknPictographFactory.cpp", "AknPictographDrawer.cpp",
               "AknPictographAnimator.cpp", "AknPictographPanic.cpp",
               "AknStaticPictographDefKey.cpp",
               "AknAnimatedPictographDefKey.cpp", "AknPictographExport.cpp"]

# Provider order and defs, restated here independently of the build script so a
# change there cannot silently redefine what "genuine" means.
PROVIDERS = [
    ("euser", EKA / "bx86gcc" / "euseru.def",
     PORT / "EUSER.DLL"),
    ("fbscli", GRAPH / "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF",
     PORT / "genuine" / "build" / "FBSCLI.DLL"),
    ("cone", CLASSICUI / "lafagnosticuifoundation" / "cone" / "eabi" /
     "CONEU.DEF", PORT / "genuine" / "build" / "CONE.DLL"),
    ("gdi", GRAPH / "graphicsdeviceinterface" / "gdi" / "eabi" / "GDI2U.def",
     PORT / "genuine" / "build" / "GDI.DLL"),
    ("bitgdi", GRAPH / "graphicsdeviceinterface" / "bitgdi" / "eabi" /
     "BITGDI2U.DEF", PORT / "genuine" / "build" / "BITGDI.DLL"),
]

# Every import this image makes, per provider, sorted -- the order the build
# emits them in.  These are the call sites of the seven genuine sources; the
# test re-derives each ordinal from the provider's genuine def and requires the
# image to agree, and requires the symbol to be present in that def and not
# ABSENT.
EXPECTED = {
    "euser": [
        "_ZN10TBufBase16C2Ei",                            # TBufBase16 ctor
        "_ZN12CleanupStack13PopAndDestroyEi",
        "_ZN12CleanupStack13PopAndDestroyEv",
        "_ZN12CleanupStack3PopEi",
        "_ZN12CleanupStack3PopEv",
        "_ZN12CleanupStack5PushLE12TCleanupItem",         # PushL(TCleanupItem)
        "_ZN12CleanupStack5PushLEP5CBase",
        "_ZN17RPointerArrayBase16HeapSortUnsignedEv",
        "_ZN17RPointerArrayBase17InsertIsqUnsignedEji",
        "_ZN17RPointerArrayBase5CloseEv",
        "_ZN17RPointerArrayBase5ResetEv",
        "_ZN17RPointerArrayBase6AppendEPKv",
        "_ZN17RPointerArrayBase6RemoveEi",
        "_ZN17RPointerArrayBaseC2Ei",
        "_ZN4TKeyC2Ei14TKeyCmpNumeric",
        "_ZN4User12BinarySearchEiRK4TKeyRi",              # BinarySearch
        "_ZN4User12LeaveIfErrorEi",
        "_ZN4User4FreeEPv",                               # port delete
        "_ZN4User5PanicERK7TDesC16i",                     # panic.cpp
        "_ZN4User6AllocLEi",                              # new(ELeave)
        "_ZN4User7AllocZLEi",
        "_ZN5CBase10Extension_EjRPvS0_",
        "_ZN5CBaseD2Ev",
        "_ZN5TRect12IntersectionERKS_",
        "_ZN5TRect4MoveERK6TPoint",
        "_ZN5TRect4MoveEii",
        "_ZN5TRectC1Eiiii",
        "_ZN5TRectC1ERK5TSize",
        "_ZN6TDes164CopyERK7TDesC16",
        "_ZN6TDes166AppendERK7TDesC16",
        "_ZN6TDes169AppendNumEx",
        "_ZN7CActive6CancelEv",
        "_ZN7HBufC167NewMaxLEi",
        "_ZN9CPeriodic4NewLEi",                           # animation timer
        "_ZN9CPeriodic5StartE27TTimeIntervalMicroSeconds32S0_9TCallBack",
        "_ZNK17RPointerArrayBase15FindIsqUnsignedEj",
        "_ZNK17RPointerArrayBase2AtEi",
        "_ZNK17RPointerArrayBase5CountEv",
        "_ZNK4TKey7CompareEii",
        "_ZNK5TRect5WidthEv",
        "_ZNK5TRect6HeightEv",
        "_ZNK6TPointngEv",
        "_ZNK7TDesC163PtrEv",
        "_ZNK7TDesC164LeftEi",
    ],
    "fbscli": [
        "_ZN10CFbsBitmap4LoadERK7TDesC16li",              # Load(mbm file)
        "_ZN10CFbsBitmap6CreateERK5TSize12TDisplayMode",
        "_ZN10CFbsBitmapC1Ev",
    ],
    "cone": [
        "_ZN10CCoeStatic20CCoeStatic_Reserved1Ev",
        "_ZN10CCoeStatic20CCoeStatic_Reserved2Ev",
        "_ZN10CCoeStaticC2E4TUidNS_6TScopeE",
        "_ZN10CCoeStaticD2Ev",
        "_ZN22MCoeForegroundObserver33MCoeForegroundObserver_Reserved_1Ev",
        "_ZN22MCoeForegroundObserver33MCoeForegroundObserver_Reserved_2Ev",
        "_ZN22MCoeForegroundObserverC2Ev",
        "_ZN7CCoeEnv22AddForegroundObserverLER22MCoeForegroundObserver",
        "_ZN7CCoeEnv24RemoveForegroundObserverER22MCoeForegroundObserver",
        "_ZN7CCoeEnv6StaticE4TUid",
        "_ZN7CCoeEnv6StaticEv",
    ],
    "gdi": [
        "_ZNK5CFont11MeasureTextERK7TDesC16PKNS_17TMeasureTextInputEPNS_18TMeasureTextOutputE",
        "_ZNK5CFont14AscentInPixelsEv",
        "_ZNK5CFont14HeightInPixelsEv",
        "_ZNK5CFont15DescentInPixelsEv",
        "_ZNK5CFont17CharWidthInPixelsE5TChar",
        "_ZNK5CFont17TextWidthInPixelsERK7TDesC16",
    ],
    "bitgdi": [
        "_ZN10CFbsDevice13CreateContextERP9CFbsBitGc",
        "_ZN16CFbsBitmapDevice4NewLEP10CFbsBitmap",
    ],
}

# The documented ACTIVITYMANAGER fallback (README.md,
# obj/aknpictographimpl_stubs.json): genuine imports of the genuine source whose
# library has no source and no export anywhere in this workspace.
EXPECTED_STUBS = [
    "_ZN20CUserActivityManager4NewLEN7CActive9TPriorityE",
    "_ZN20CUserActivityManager5StartEi9TCallBackS0_",
]

# Extensions that would mean art smuggled into the chunk instead of read from
# the genuine resource MBMs at run time.
ART_EXT = {".mbm", ".rsc", ".rls", ".mif", ".png", ".gif", ".bmp", ".jpg",
           ".jpeg", ".svg", ".tif", ".ico"}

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
    """name -> (value, section index, is FUNC) for defined symbols."""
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
            name_off, value, _, info, _, shndx = \
                struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                               "replace")
            if name and shndx:
                out[name] = (value, shndx, info & 0xF == 2)
    return out, sections


def mmp_fields():
    """The MMP's TARGET/TARGETTYPE/UID/SOURCE/LIBRARY lines, as written."""
    text = MMP.read_text(errors="replace")
    mmp = {"SOURCE": [], "LIBRARY": [], "USERINCLUDE": []}
    for raw in text.splitlines():
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        key = parts[0].upper()
        if key in ("SOURCE", "LIBRARY", "USERINCLUDE", "SYSTEMINCLUDE"):
            mmp.setdefault(key, []).extend(parts[1:])
        elif key in ("TARGET", "TARGETTYPE", "UID", "DEFFILE"):
            mmp[key] = parts[1:]
    return mmp


def main():
    print("== build ==")
    r = subprocess.run([sys.executable,
                        str(CHUNK / "build_aknpictographimpl.py")],
                       cwd=str(PORT), capture_output=True, text=True)
    check(r.returncode == 0, "build_aknpictographimpl.py exits 0",
          (r.stdout + r.stderr).strip().splitlines()[-1] if r.returncode else "")
    if failures:
        return finish()
    stub_note = [ln for ln in r.stdout.splitlines() if "stub " in ln]
    check(len(stub_note) == len(EXPECTED_STUBS),
          f"build reports exactly {len(EXPECTED_STUBS)} port stubs",
          str(stub_note))

    r = subprocess.run([sys.executable, str(TOOLS / "e32read.py"),
                        str(IMAGE), "--quiet"], capture_output=True, text=True)
    check(r.returncode == 0, "tools/e32read.py validates the image",
          (r.stdout + r.stderr).strip())
    if not IMAGE.exists():
        check(False, "image exists", str(IMAGE))
        return finish()

    blob = IMAGE.read_bytes()
    code_off = rd(blob, 100)

    print("== upstream MMP provenance ==")
    mmp = mmp_fields()
    check(mmp.get("TARGET") == ["AknPictographImpl.dll"],
          "MMP TARGET is AknPictographImpl.dll", str(mmp.get("TARGET")))
    check([t.upper() for t in mmp.get("TARGETTYPE", [])] == ["DLL"],
          "MMP TARGETTYPE is DLL", str(mmp.get("TARGETTYPE")))
    check(mmp["SOURCE"] == MMP_SOURCES,
          "MMP declares exactly the seven sources this build compiles",
          str(mmp["SOURCE"]))
    libs = [lib.rsplit(".", 1)[0].lower() for lib in mmp.get("LIBRARY", [])]
    check(libs == ["fbscli", "cone", "activitymanager", "euser", "gdi",
                   "bitgdi"],
          "MMP LIBRARY list is FBSCLI CONE ACTIVITYMANAGER EUSER GDI BITGDI",
          str(libs))
    staged = sorted(p.name for p in (PICTO / "src").glob("*.cpp"))
    check(sorted(MMP_SOURCES) == sorted(set(staged) -
                                        {"AknPictographInterface.cpp"}),
          "the MMP's source list covers the upstream src/ bar the one file "
          "that belongs to the companion interface DLL", f"{staged}")
    # The build script must not compile anything the MMP does not name.
    script = (CHUNK / "build_aknpictographimpl.py").read_text()
    declared = re.findall(r'"Akn[A-Za-z]+\.cpp"', script)
    check(sorted(n.strip('"') for n in declared) == sorted(MMP_SOURCES),
          "build script compiles exactly the MMP's SOURCEs",
          str(sorted(n.strip('"') for n in declared)))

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
    check(rd(blob, 44) & 1 == 1, "KImageDll flag set")
    check(struct.unpack_from("<H", blob, 122)[0] == 0x1000, "CPU is x86")
    check(rd(blob, 16) == 0x434F5045, "EPOC signature")
    # No epocstacksize/epocheapsize in the MMP: E32 defaults must survive.
    check(rd(blob, 56) == 4096 and rd(blob, 60) == 1048576 and rd(blob, 64) == 8192,
          "E32 default heap/stack sizes (the MMP overrides neither)",
          f"{rd(blob, 56)}/{rd(blob, 60)}/{rd(blob, 64)}")

    print("== export table ==")
    def_entries = gb.parse_def(DEF)
    check(len(def_entries) == 1, "the genuine .def declares one export",
          str(def_entries))
    check(def_entries == [(1, EXPORT)],
          "the .def's single entry is PictographDrawerFactoryFunctionL @ 1",
          str(def_entries))
    exp_off, exp_count = rd(blob, 88), rd(blob, 92)
    check(exp_count == 1, "export directory holds exactly one ordinal",
          str(exp_count))
    text_size = rd(blob, 96)
    target = rd(blob, exp_off)
    check(exp_off >= code_off and exp_off + 4 <= code_off + rd(blob, 48),
          "export directory lies inside the code region")
    check(target < text_size, f"export target {target:#x} is inside .text",
          hex(target))

    funcs, _ = elf_funcs(ELF.read_bytes())
    check(EXPORT in funcs, "the export symbol is present in the linked ELF")
    value, shndx, is_func = funcs.get(EXPORT, (0, 0, False))
    check(is_func, "the export symbol is a FUNC, not an object/stub")
    check(value - CODE_BASE == target,
          "export target is exactly the compiled PictographDrawerFactoryFunctionL",
          f"elf {value - CODE_BASE:#x} vs image {target:#x}")

    print("== import blocks ==")
    imp_off = rd(blob, 108)
    blocks_n = rd(blob, 84)
    check(blocks_n == len(PROVIDERS),
          f"{len(PROVIDERS)} PE2 import blocks (one per bound provider)",
          str(blocks_n))
    size, = struct.unpack_from("<I", blob, imp_off)
    names_end = imp_off + 4 + size
    blocks = []
    for i in range(blocks_n):
        name_off, count = struct.unpack_from("<Ii", blob, imp_off + 4 + 8 * i)
        name = blob[imp_off + name_off:names_end].split(b"\0", 1)[0]
        blocks.append((name, count))

    iat_start = text_size
    slot = 0
    for (key, deff, resident), (name, count) in zip(PROVIDERS, blocks):
        check(name == pe2_dll_name(key).split(b"\0", 1)[0],
              f"import block names the resident {key.upper()} image",
              f"{name!r} != {pe2_dll_name(key)!r}")
        # Fail closed: a block may only name a provider whose genuine image is
        # resident, otherwise the kernel loader would fail the load.
        check(resident.exists(), f"provider image {resident.name} is resident",
              str(resident))
        check(count == len(EXPECTED[key]),
              f"{len(EXPECTED[key])} {key} import slots", str(count))
        names_ords = def_table(deff)[0]
        by_name = {n: o for o, n in names_ords.items()}
        absent = def_table(deff)[1]
        expected_ords = []
        for sym in sorted(EXPECTED[key]):
            check(sym in by_name,
                  f"{sym} is a genuine {deff.name} export", "")
            ordinal = by_name.get(sym, 0)
            check(ordinal not in absent,
                  f"{sym} is not ABSENT in {deff.name}", f"ordinal {ordinal}")
            expected_ords.append(ordinal)
        iat = [rd(blob, code_off + iat_start + 4 * (slot + k))
               for k in range(count)]
        check(iat == expected_ords,
              f"IAT ordinals for {key} match the genuine def, in order",
              f"{iat} != {expected_ords}")
        slot += count
    check(rd(blob, 92) != 0 and slot == sum(c for _, c in blocks),
          "every IAT slot belongs to exactly one block", str(slot))

    print("== ordinal provenance ==")
    if EUSER_IMAGE.exists():
        staged_count = rd(EUSER_IMAGE.read_bytes(), 92)
        check(staged_count == len(def_table(EUSER_DEF)[0]),
              "staged EUSER.DLL export count equals euseru.def's ordinals",
              f"{staged_count} vs {len(def_table(EUSER_DEF)[0])}")
    else:
        print(f"  skip {EUSER_IMAGE} absent: ordinal provenance unverified")

    print("== documented ACTIVITYMANAGER fallback ==")
    stubs = json.loads((CHUNK / "obj" / "aknpictographimpl_stubs.json")
                       .read_text())
    check(stubs["stubs"] == sorted(EXPECTED_STUBS),
          "stub manifest is exactly the two CUserActivityManager call sites",
          str(stubs["stubs"]))
    exported = {n for _, n in def_entries}
    check(not (set(EXPECTED_STUBS) & exported), "no stub is exported")
    # They must be a genuine absence, not a name invented here: no provider def
    # in the workspace may carry them, and BAFL (the library the S60 shim
    # forwards to) certainly may not.
    for deff in [d for _, d, _ in PROVIDERS]:
        names = set(def_table(deff)[0].values())
        check(not (set(EXPECTED_STUBS) & names),
              f"no stub symbol appears in {deff.name} (absent, not faked)")
    bafl = (UP / "oss.FCL.sf.os.ossrv" / "lowlevellibsandfws" / "apputils" /
            "eabi" / "BAFLu.DEF")
    bafl_names = set(def_table(bafl)[0].values())
    check(not (set(EXPECTED_STUBS) & bafl_names),
          "BAFL's genuine eabi def exports no CUserActivityManager member")
    # And they are not defined as compiled code pretending to be the library:
    # the only definition is the generated zero-returning stub object.
    stub_asm = (CHUNK / "imports" / "aknpictographimpl_stubs.S").read_text()
    for sym in EXPECTED_STUBS:
        check(f"{sym}:" in stub_asm,
              f"{sym} is defined only in the generated stub file")

    print("== no pictograph art ==")
    # The generated casefold include tree aliases the upstream generated/*.mbm
    # so the genuine headers can include them; those aliases must be symlinks
    # into the read-only upstream tree, never payload copied into this chunk.
    art = [p for p in CHUNK.rglob("*")
           if p.is_file() and p.suffix.lower() in ART_EXT]
    copied = [p for p in art if not p.is_symlink()]
    outside = [p for p in art if p.is_symlink() and
               PICTO not in p.resolve().parents]
    check(not copied,
          "no bitmap/resource payload is a real file in this chunk", str(copied))
    check(not outside,
          "every art alias in this chunk points into the read-only upstream "
          "generated tree", str(outside))
    check(rd(blob, 52) == 0 and rd(blob, 68) == 0,
          "image has empty data and bss (no embedded tables or art)",
          f"data={rd(blob, 52)} bss={rd(blob, 68)}")
    # Glyph art can only come from the genuine generated MBMs the MMP's own
    # build produces; this chunk must not copy or synthesise them.
    mbm = sorted(p.name for p in (PICTO / "generated").glob("*.mbm"))
    check(len(mbm) == 10,
          "the genuine generated MBMs still live only in the read-only "
          "upstream tree", str(mbm))
    constants = (PICTO / "inc" / "AknPictographConstants.h").read_text()
    check("z:\\\\resource\\\\aknpictograph" in constants and
          "z:\\\\resource\\\\aknpictographmask" in constants and
          '".mbm"' in constants,
          "glyph art is loaded at run time from the genuine resource MBMs")

    print("== fail-closed guards ==")
    # Positive proof of both fail-closed paths, by re-running the module build
    # in memory: (1) with the declared stub list emptied, an unresolved symbol
    # must stop the build instead of becoming a zero; (2) with an export added
    # to a scratch copy of the .def, a slot with no compiled source must stop
    # the build instead of being filled with a stub that would look genuine.
    guard = (
        "import importlib.util, sys, tempfile, pathlib\n"
        "spec = importlib.util.spec_from_file_location('bm', sys.argv[1])\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
        "m = mod.MODULES['aknpictographimpl']\n"
        "keep = list(m['allowed_stubs'])\n"
        "m['allowed_stubs'] = []\n"
        "try:\n"
        "    mod.build_module('aknpictographimpl', m, compile_only=True)\n"
        "except SystemExit as exc:\n"
        "    assert 'refusing to zero-fill' in str(exc), exc\n"
        "    print('GUARD1 OK')\n"
        "else:\n"
        "    raise SystemExit('GUARD1 MISSING')\n"
        "m['allowed_stubs'] = keep\n"
        "real = pathlib.Path(m['def']).read_text()\n"
        "fake = pathlib.Path(tempfile.mkdtemp()) / 'Fake.DEF'\n"
        "fake.write_text(real + '\\t_Z24NoSuchPictographExportFunctionv @ 2 NONAME\\n')\n"
        "m['def'] = fake\n"
        "try:\n"
        "    mod.build_module('aknpictographimpl', m, compile_only=False)\n"
        "except SystemExit as exc:\n"
        "    assert 'emit a stub export' in str(exc), exc\n"
        "    print('GUARD2 OK')\n"
        "else:\n"
        "    raise SystemExit('GUARD2 MISSING')\n")
    r = subprocess.run([sys.executable, "-c", guard,
                        str(CHUNK / "build_aknpictographimpl.py")],
                       cwd=str(PORT), capture_output=True, text=True)
    check(r.returncode == 0 and "GUARD1 OK" in r.stdout,
          "an unresolved symbol outside the declared stub list stops the build",
          (r.stdout + r.stderr).strip().splitlines()[-1] if r.returncode else "")
    check(r.returncode == 0 and "GUARD2 OK" in r.stdout,
          "an export with no compiled source stops the build",
          (r.stdout + r.stderr).strip().splitlines()[-1] if r.returncode else "")
    return finish()


def finish():
    if failures:
        print(f"FAIL: {len(failures)} check(s) failed")
        return 1
    print("PASS: genuine AKNPICTOGRAPHIMPL.DLL build contract holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
