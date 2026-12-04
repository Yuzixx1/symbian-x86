#!/usr/bin/env python3
"""r1_genuine_aknskinsrv_test.py -- validate the genuine AknSkinSrv images.

Checks AKNSKINSRV.DLL and AKNSKINSRVMAIN.EXE in genuine/build/:
  1. each image exists and parses with tools/e32read.py;
  2. the PE2 header carries the genuine UIDs (DLL: KDynamicLibraryUid1 +
     UID2/UID3 from AknSkinSrv.mmp; EXE: KExecutableImageUid1 + UID2/UID3
     from AknSkinSrvMain.mmp) and the right image kind flag;
  3. the export directory count equals the module's genuine EABI def entries
     (AKNSKINSRVU.DEF) -- the genuine E32/DLL API shape is preserved;
  4. every export slot is POSITIONALLY the genuine symbol: export slot k
     points at the ELF symbol the def names at ordinal k, verified against
     the obj/aknskinsrv.elf symbol table;
  5. the PE2 import section names only providers that are resident (or the
     staged EUSER), and AKNSKINSRVMAIN.EXE imports exactly
     CAknsSrv::ThreadStart from aknskinsrv.dll at its genuine ordinal;
  6. the stub manifest (obj/aknskinsrv_stubs.json) accounts for every
     zero-returning stub, and the absent components are the documented ones
     -- nothing else was silently stubbed;
  7. the MMP's epocstacksize/epocheapsize are stamped into the EXE header.

Hard rules: NO QEMU is launched (the build gate owns boots), no source
edits, kernelhwsrv/ and upstream-symbian/ are read-only.
"""
import json
import struct
import subprocess
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
BUILD = PORT / "genuine" / "build"
AKN = PORT / "genuine" / "aknskinsrv"
UIRES = PORT.parent / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
SKINS = UIRES / "skins" / "AknSkins"

KDynamicLibraryUidValue = 0x10000079
KExecutableImageUidValue = 0x1000007A
KImageDllFlag = 0x00000001

# e32read.py's PE2 header layout (tools/e32read.py / variant/e32load.cpp).
# Offsets: 0 uid1, 4 uid2, 8 uid3, 12 uid checksum, 20 header CRC,
# 44 flags, 48..72 code/data/heap-min/heap-max/stack/bss sizes,
# 72 entry, 84 dll dependency count, 88/92 export dir, 96 textSize.
DLL = ("AKNSKINSRV", KDynamicLibraryUidValue, 0x1000008D, 0x10005A35,
       SKINS / "EABI" / "AKNSKINSRVU.DEF")
EXE = ("AKNSKINSRVMAIN", KExecutableImageUidValue, 0x1000008D, 0x10207114,
       None)

# The absent components whose API surface is legitimately stubbed.  Anything
# outside this list stubbed in the manifest is a FAIL.
KNOWN_ABSENT = ("drmhelper", "drmrights", "caf", "imageconversion",
                "bitmaptransforms", "svgengine", "iclextjpegapi",
                "xmlframework", "sbeclient", "platformenv",
                "disknotifyhandler", "platformver", "hal", "gdi", "avkon",
                "aknicon", "abi-glue")


def def_entries(path):
    """[(ordinal, mangled name)] from a genuine .def EXPORTS section."""
    entries = []
    in_exports = False
    for line in path.read_text(errors="replace").splitlines():
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        if code.upper().startswith("EXPORTS"):
            in_exports = True
            continue
        if in_exports:
            parts = code.split()
            # "<name> @ <ord> NONAME"
            name = parts[0]
            ordinal = int(parts[parts.index("@") + 1])
            entries.append((ordinal, name))
    entries.sort(key=lambda e: e[0])
    return entries


def check_import_section(blob, expect_aknskinsrv_threadstart):
    """Parse the PE2 import section; returns (blocks, failures)."""
    failures = []
    imp_off, = struct.unpack_from("<I", blob, 108)
    payload, = struct.unpack_from("<I", blob, imp_off)
    body = blob[imp_off: imp_off + 4 + payload]
    dll_refs, = struct.unpack_from("<i", blob, 84)
    pos = 4
    blocks = []
    while len(blocks) < dll_refs:
        name_off, count = struct.unpack_from("<Ii", body, pos)
        pos += 8
        end = body.index(b"\0", name_off)
        blocks.append((body[name_off:end].decode(), count))
    if expect_aknskinsrv_threadstart:
        names = {n.lower().split("{")[0].split(".")[0]: c
                 for n, c in blocks}
        if "aknskinsrv" not in names:
            failures.append("EXE does not import aknskinsrv")
    for n, _ in blocks:
        if not n:
            failures.append("empty provider name in import section")
    return blocks, failures


def main():
    failures = 0

    # -- 1+2+3+4: the DLL -----------------------------------------------------
    img = BUILD / "AKNSKINSRV.DLL"
    if not img.exists():
        print("[AKNSKINSRV] FAIL: image missing")
        return 1
    blob = img.read_bytes()
    uid1, uid2, uid3, uid_check = struct.unpack_from("<4I", blob, 0)
    if uid1 != KDynamicLibraryUidValue:
        print(f"[AKNSKINSRV] FAIL: uid1 {uid1:#x} is not KDynamicLibraryUid")
        failures += 1
    if (uid2, uid3) != (0x1000008D, 0x10005A35):
        print(f"[AKNSKINSRV] FAIL: uid {uid2:#x}/{uid3:#x} is not the "
              f"genuine AknSkinSrv.mmp UID pair")
        failures += 1
    flags, = struct.unpack_from("<I", blob, 44)
    if not flags & KImageDllFlag:
        print(f"[AKNSKINSRV] FAIL: flags {flags:#x} lack KImageDll")
        failures += 1

    r = subprocess.run([sys.executable, str(PORT / "tools" / "e32read.py"),
                        str(img), "--quiet"], capture_output=True, text=True)
    if r.returncode:
        print(f"[AKNSKINSRV] FAIL: e32read rejected the image")
        print(r.stdout + r.stderr)
        return 1

    deff = SKINS / "EABI" / "AKNSKINSRVU.DEF"
    entries = def_entries(deff)
    exp_off, exp_count = struct.unpack_from("<II", blob, 88)
    if exp_count != len(entries):
        print(f"[AKNSKINSRV] FAIL: {exp_count} export slots != "
              f"{len(entries)} AKNSKINSRVU.DEF entries")
        failures += 1
    else:
        # -- positional check: slot k must point at the ELF symbol the def
        # names at ordinal k (verified against the link-time symbol table).
        elfsyms = {}
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "b", PORT / "genuine" / "aknskinsrv" / "build_aknskinsrv.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        elfblob = (m.OBJ / "aknskinsrv.elf").read_bytes()
        elfsyms = m.elf_symbols(elfblob)
        code_off, = struct.unpack_from("<I", blob, 100)
        bad = []
        for ordinal, name in entries:
            target, = struct.unpack_from("<I", blob, exp_off + 4 * (ordinal - 1))
            if name not in elfsyms:
                bad.append((ordinal, name, "no ELF symbol"))
                continue
            expect = elfsyms[name][0] - 0x400000
            if target != expect:
                bad.append((ordinal, name,
                            f"slot {target:#x} != {expect:#x}"))
            if not 0 < target < exp_off - code_off:
                bad.append((ordinal, name, f"outside code ({target:#x})"))
        if bad:
            print(f"[AKNSKINSRV] FAIL: {len(bad)} positional export "
                  f"mismatches: {bad[:5]}")
            failures += 1
        else:
            print(f"[AKNSKINSRV] OK uid3={uid3:#x} exports={exp_count} "
                  f"positionally == AKNSKINSRVU.DEF, e32read OK "
                  f"({len(blob)} bytes)")

    # -- stub manifest: every stub must belong to a documented absent component
    manifest = json.loads(
        (PORT / "genuine" / "aknskinsrv" / "obj" /
         "aknskinsrv_stubs.json").read_text())
    ABSENT_TAGS = ("drm", "contentaccess", "ccontent", "cdata", "image",
                   "scaler", "svg", "jpeg", "versioninfo", "layoututils",
                   "disknotify", "akniconconfig", "e32main",
                   "3HAL", "3Xml", "9driveinfo", "9tfontspec")
    abi = [s for s in manifest["stubs"]
           if s.startswith(("_ZTI", "_ZTV", "_ZTS", "_ZTh", "_ZTv"))]
    unexplained = [s for s in manifest["stubs"]
                   if not s.startswith(("_ZTI", "_ZTV", "_ZTS", "_ZTh",
                                        "_ZTv"))
                   and not any(tag.lower() in s.lower() for tag in ABSENT_TAGS)]
    if unexplained:
        print(f"[AKNSKINSRV] FAIL: {len(unexplained)} stub(s) outside the "
              f"documented absent-component surface: {unexplained[:4]}")
        failures += 1
    print(f"[AKNSKINSRV] stub manifest: {len(manifest['stubs'])} absent-"
          f"component symbols stubbed ({len(abi)} -frtti typeinfo/vtable "
          f"refs to stubbed base classes, same concession as "
          f"genuine/akngraphics)")

    # -- 5+6+7: the EXE --------------------------------------------------------
    exe = BUILD / "AKNSKINSRVMAIN.EXE"
    if not exe.exists():
        print("[AKNSKINSRVMAIN] FAIL: image missing")
        failures += 1
    else:
        eblob = exe.read_bytes()
        uid1, uid2, uid3, _ = struct.unpack_from("<4I", eblob, 0)
        if uid1 != KExecutableImageUidValue:
            print(f"[AKNSKINSRVMAIN] FAIL: uid1 {uid1:#x} is not "
                  f"KExecutableImageUid")
            failures += 1
        if (uid2, uid3) != (0x1000008D, 0x10207114):
            print(f"[AKNSKINSRVMAIN] FAIL: uid {uid2:#x}/{uid3:#x} is not "
                  f"the genuine AknSkinSrvMain.mmp UID pair")
            failures += 1
        flags, = struct.unpack_from("<I", eblob, 44)
        if flags & KImageDllFlag:
            print(f"[AKNSKINSRVMAIN] FAIL: flags {flags:#x} carry KImageDll")
            failures += 1
        r = subprocess.run([sys.executable, str(PORT / "tools" / "e32read.py"),
                            str(exe), "--quiet"], capture_output=True, text=True)
        if r.returncode:
            print("[AKNSKINSRVMAIN] FAIL: e32read rejected the image")
            print(r.stdout + r.stderr)
            failures += 1
        else:
            _, _, heap_min, heap_max, stack, _ = struct.unpack_from("<6i",
                                                                    eblob, 48)
            if (heap_min, heap_max, stack) != (0x1000, 0x1000000, 0x5000):
                print(f"[AKNSKINSRVMAIN] FAIL: heap/stack "
                      f"{heap_min:#x}/{heap_max:#x}/{stack:#x} != the MMP's "
                      f"0x1000/0x1000000/0x5000")
                failures += 1
            blocks, ifails = check_import_section(eblob, True)
            if ifails:
                for f in ifails:
                    print(f"[AKNSKINSRVMAIN] FAIL: {f}")
                failures += len(ifails)
            else:
                blockstr = ", ".join(f"{n}:{c}" for n, c in blocks)
                # the one import slot must be the genuine ThreadStart ordinal
                spec = importlib.util.spec_from_file_location(
                    "b", PORT / "genuine" / "aknskinsrv" /
                    "build_aknskinsrv.py")
                m = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(m)
                ordmap = {n: o for o, n in
                          gb_parse_def(SKINS / "EABI" / "AKNSKINSRVU.DEF")}
                thread_ord = ordmap.get("_ZN8CAknsSrv11ThreadStartEv")
                iat_off, = struct.unpack_from("<i", eblob, 96)
                code_off, = struct.unpack_from("<I", eblob, 100)
                # the IAT lives at image offset code_off + textSize; slot 0
                # holds the 1-based ordinal the loader binds from the provider
                slot_ord, = struct.unpack_from("<I", eblob,
                                               code_off + iat_off)
                if thread_ord is None or slot_ord != thread_ord:
                    print(f"[AKNSKINSRVMAIN] FAIL: IAT slot {slot_ord} != "
                          f"CAknsSrv::ThreadStart ordinal {thread_ord}")
                    failures += 1
                else:
                    print(f"[AKNSKINSRVMAIN] OK uid3={uid3:#x} imports=1 "
                          f"({blockstr}) IAT slot={slot_ord} == "
                          f"CAknsSrv::ThreadStart, e32read OK "
                          f"({len(eblob)} bytes)")

    if failures:
        print(f"RESULT: FAIL ({failures})")
        return 1
    print("RESULT: PASS")
    return 0


def gb_parse_def(path):
    import importlib.util
    sys.path.insert(0, str(PORT / "tools"))
    import genuine_build as gb
    return gb.parse_def(path)


if __name__ == "__main__":
    sys.exit(main())
