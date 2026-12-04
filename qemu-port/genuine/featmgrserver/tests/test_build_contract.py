#!/usr/bin/env python3
"""test_build_contract.py -- build contract for genuine FEATMGRSERVER.EXE.

Narrow on purpose: it asserts the invariants that make this image *genuine*
rather than merely well-formed, and nothing else.

  1. genuine/featmgrserver/build_featmgrserver.py builds clean with ZERO port
     stubs and tools/e32read.py accepts the result.
  2. The build description IS group/featmgrserver.mmp: the compiled SOURCE list
     (names and order), the two SOURCEPATHs, the USERINCLUDE set, TARGET,
     TARGETTYPE, UID2/UID3 and the five LIBRARY lines are re-read from the
     read-only MMP and compared field by field.  A source added, dropped or
     reordered by the port fails here.
  3. E32 header identity: UID1 KExecutableImageUidValue (an EXE, not a DLL),
     UID2 == UID3 == 0x10205054 (the MMP's own comment: "just use same UID"),
     matching UID checksum, valid header CRC, KImageDll CLEAR, x86, PE2 import
     format, 5 provider refs (the MMP's five LIBRARY lines), EPOC signature.
  4. No export directory.  featmgrserver.mmp names no deffile and the kernel
     loader rejects exports on a non-DLL image, so exportDirOff/exportDirCount
     are zero and codeSize is exactly the IAT end -- nothing else pads .text.
  5. Import blocks: exactly 5 PE2 blocks naming the resident provider images
     the MMP's LIBRARY lines call for (euser, efsrv, estor, ecom, bafl); the IAT
     words at textSize are exactly the ordinals the genuine EABI defs give each
     imported symbol, in obj/featmgrserver_imports.json order; no imported
     ordinal is ABSENT in its def.
  6. Entry chain: _start sits at code base (what the E32 header's entry offset
     zero means), app_main tail-calls the genuine E32Main compiled from
     src/serverexe/featmgrstartup.cpp, and E32Main is a real body -- it calls
     the genuine CTrapCleanup::New import -- not a zero-returning stub.
  7. Fail closed / no fabricated feature answer.  obj/featmgrserver_stubs.json
     is empty, so every dependency of the image is a real PE2 import or genuine
     compiled code; the only non-upstream translation units in the link are the
     two named port-glue files (imports/port_shims.cpp, port_entry.cpp) plus the
     port loader's own start.S/runtime.c; and the registry's genuine data path
     is present as real imports -- feature files through estor's
     RFileReadStream, the feature-info plugin enumeration through ecom's
     REComSession, the feature data directory scan through efsrv's RFs/CDir.
     Nothing in the image answers a feature query locally.

Usage (from qemu-port/):
  python3 genuine/featmgrserver/tests/test_build_contract.py
Exit 0 = PASS.
"""
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # genuine/featmgrserver/tests
CHUNK = HERE.parent                             # genuine/featmgrserver
PORT = CHUNK.parent.parent                      # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
FILESRV = REPO / "kernelhwsrv" / "userlibandfileserver" / "fileserver"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
FEATMGR = PDATA / "featuremgmt" / "featuremgr"
STORE = PDATA / "persistentstorage" / "store"
APPSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
APPUTILS = APPSRV / "lowlevellibsandfws" / "apputils"
PLUGFW = APPSRV / "lowlevellibsandfws" / "pluginfw" / "Framework"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb                                   # noqa: E402
from elf2e32 import pe2_dll_name, K_IMAGE_IMP_FMT_PE2       # noqa: E402
from mke32 import (crc32_symbian, uid_checksum,              # noqa: E402
                   KImageCrcInitialiser, KExecutableImageUidValue)

IMAGE = PORT / "genuine" / "build" / "FEATMGRSERVER.EXE"
ELF = CHUNK / "obj" / "featmgrserver.elf"
MMP = FEATMGR / "group" / "featmgrserver.mmp"

CODE_BASE = 0x400000
UID2, UID3 = 0x10205054, 0x10205054          # group/featmgrserver.mmp
N_PROVIDERS = 5                              # the MMP's five LIBRARY lines

# scope -> the genuine EABI def the provider image exports from
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": FILESRV / "eabi" / "efsrvu.def",
    "estor": STORE / "eabi" / "estor3.def",
    "ecom": PLUGFW / "eabi" / "EComu.def",
    "bafl": APPUTILS / "eabi" / "BAFLu.DEF",
}
PROVIDER_ORDER = ["euser", "efsrv", "estor", "ecom", "bafl"]

# The only translation units in the link that are not upstream source.  Both are
# named for what they supply and neither carries server logic.
PORT_GLUE = {"port_shims.cpp": "the freeing operator delete EUSER does not export",
             "port_entry.cpp": "app_main -> E32Main, the port loader's entry"}

E32MAIN = "_Z7E32Mainv"
APP_MAIN = "app_main"
CTRAPCLEANUP_NEW = "_ZN12CTrapCleanup3NewEv"

# The registry's genuine data path: feature data files, plugin implementations,
# feature data directories.  All three must be real PE2 imports.
REGISTRY_DATA_PATH = {
    "RFileReadStream::Open": "_ZN15RFileReadStream4OpenER3RFsRK7TDesC16j",
    "REComSession::ListImplementationsL": (
        "_ZN12REComSession20ListImplementationsLE4TUidRK19TEComResolverParamsS0_"
        "R13RPointerArrayI26CImplementationInformationE"),
    "RFs::GetDir": "_ZNK3RFs6GetDirERK7TDesC16jjRP4CDir",
}

failures = []


def check(cond, what, detail=""):
    if cond:
        print(f"  ok   {what}")
    else:
        print(f"  FAIL {what}{': ' + detail if detail else ''}")
        failures.append(what)


def rd(blob, off):
    return struct.unpack_from("<I", blob, off)[0]


def parse_mmp(path):
    """Read group/featmgrserver.mmp, keeping only the branch a real (non-test)
    build compiles: every `#ifdef/#ifndef __FEATMGR_TESTCFG__` region that would
    be taken when the symbol is *defined* is dropped."""
    keep, stack = [], []
    for line in Path(path).read_text(errors="replace").splitlines():
        s = line.strip()
        if s.startswith("#ifdef") or s.startswith("#ifndef") or s.startswith("#if "):
            negated = s.startswith("#ifndef")
            stack.append({"negated": negated, "skipping": False})
            # __FEATMGR_TESTCFG__ is never defined by this build: an #ifdef opens
            # a region to skip, an #ifndef opens one to keep.
            if "__FEATMGR_TESTCFG__" in s:
                stack[-1]["skipping"] = not negated
            continue
        if s.startswith("#else") and stack:
            stack[-1]["skipping"] = not stack[-1]["skipping"]
            continue
        if s.startswith("#endif") and stack:
            stack.pop()
            continue
        if any(f["skipping"] for f in stack):
            continue
        code = s.split("//", 1)[0].strip()
        if code:
            keep.append(code)
    mmp = {"source": [], "library": [], "userinclude": [], "sourcepath": [],
           "keyword": {}}
    srcpath = None
    for code in keep:
        parts = code.split()
        kw = parts[0].upper()
        mmp["keyword"].setdefault(kw, []).append(" ".join(parts[1:]))
        if kw == "SOURCEPATH":
            srcpath = parts[1]
            mmp["sourcepath"].append(srcpath)
        elif kw == "SOURCE":
            mmp["source"].append((srcpath, parts[1]))
        elif kw == "LIBRARY":
            mmp["library"].append(parts[1])
        elif kw == "USERINCLUDE":
            mmp["userinclude"].append(parts[1])
    return mmp


def elf_symbols(blob):
    """name -> (value, size, is FUNC) for defined symbols."""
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
                out[name] = (value, size, info & 0xF == 2)
    return out


def branch_target(blob, code_off, value, size, opcode):
    """Target of the first `opcode rel32` inside the function at virtual
    address `value`/`size` bytes long, as a code offset from CODE_BASE."""
    start = code_off + (value - CODE_BASE)
    for i in range(start, start + max(size - 4, 1)):
        if blob[i] == opcode:
            rel, = struct.unpack_from("<i", blob, i + 1)
            return (value + (i + 5 - start) + rel) - CODE_BASE
    return None


def main():
    print("== build ==")
    r = subprocess.run([sys.executable, str(CHUNK / "build_featmgrserver.py")],
                       cwd=str(PORT), capture_output=True, text=True)
    check(r.returncode == 0, "build_featmgrserver.py exits 0",
          (r.stdout + r.stderr).strip().splitlines()[-1] if r.returncode else "")
    if failures:
        return finish()
    stub_lines = [ln for ln in r.stdout.splitlines() if "stub " in ln]
    check(stub_lines == [], "build reports zero port stubs", str(stub_lines))
    check(not (CHUNK / "imports" / "featmgrserver_stubs.S").exists(),
          "no generated stub source exists to fall back on")
    iat_line = [ln for ln in r.stdout.splitlines() if "-> IAT at" in ln]
    if not iat_line:
        check(False, "the build reports where the IAT starts")
        return finish()
    iat_start = int(iat_line[0].split("-> IAT at")[1].split()[0], 16)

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

    print("== the build description is the genuine MMP ==")
    mmp = parse_mmp(MMP)
    sys.path.insert(0, str(CHUNK))
    import build_featmgrserver as bm                             # noqa: E402
    mod = bm.MODULES["featmgrserver"]
    check(mod["mmp"] == MMP, "the module is built from group/featmgrserver.mmp",
          str(mod["mmp"]))
    mmp_sources = [name for _, name in mmp["source"]]
    built_sources = [s.name for s in mod["sources"]]
    check(built_sources == mmp_sources,
          "compiled SOURCE list is the MMP's list, in MMP order",
          f"{built_sources} != {mmp_sources}")
    mmp_srcpaths = {
        "../src/serverexe": FEATMGR / "src" / "serverexe",
        "../src/shared": FEATMGR / "src" / "shared",
    }
    wrong_dir = [(sp, n) for sp, n in mmp["source"]
                 if not (mmp_srcpaths[sp] / n).is_file()]
    check(wrong_dir == [], "every SOURCE resolves under its MMP SOURCEPATH",
          str(wrong_dir[:3]))
    check([p.name for p in mod["sources"]] == mmp_sources and
          {s.parent for s in mod["sources"]} ==
          {mmp_srcpaths[sp] for sp, _ in mmp["source"]},
          "each source is compiled from the SOURCEPATH the MMP names")
    mmp_userinclude = {
        "../src/inc": FEATMGR / "src" / "inc",
        "../inc": FEATMGR / "inc",
        "../src/serverexe": FEATMGR / "src" / "serverexe",
    }
    check(mod["incs"] == [mmp_userinclude[p] for p in mmp["userinclude"]],
          "USERINCLUDE set is the MMP's, in order",
          f"{[str(p) for p in mod['incs']]} vs {mmp['userinclude']}")
    check(mmp["keyword"]["TARGET"] == ["featmgrserver.exe"],
          "TARGET is featmgrserver.exe (non-test branch)",
          str(mmp["keyword"]["TARGET"]))
    check(mmp["keyword"]["TARGETTYPE"] == ["exe"], "TARGETTYPE is exe",
          str(mmp["keyword"]["TARGETTYPE"]))
    uid_line = mmp["keyword"]["UID"][0].split()
    check([int(x, 16) for x in uid_line] == [UID2, UID3],
          "the MMP's UID2 and UID3 are both 0x10205054", str(uid_line))
    check((mod["uid2"], mod["uid3"]) == (UID2, UID3),
          "the build stamps the MMP's UID2/UID3", str((mod["uid2"], mod["uid3"])))
    check(mod["def"] is None, "the MMP names no deffile, so the build exports "
                              "nothing")
    mmp_libs = sorted(lib[:-4].lower() for lib in mmp["library"])
    check(mmp_libs == sorted(PROVIDER_ORDER),
          "the MMP's LIBRARY lines are exactly the five provider scopes",
          f"{mmp_libs} != {sorted(PROVIDER_ORDER)}")
    check(sorted(k for k, _ in bm.PROVIDER_DEFS) == sorted(PROVIDER_ORDER),
          "the builder's provider defs cover exactly those five libraries")
    check(all(deff.is_file() for _, deff in bm.PROVIDER_DEFS),
          "every provider def is a genuine EABI .def present in the tree")

    print("== E32 header identity ==")
    check(rd(blob, 0) == KExecutableImageUidValue,
          "UID1 is KExecutableImageUidValue (EXE)", hex(rd(blob, 0)))
    check(rd(blob, 4) == UID2, f"UID2 is the MMP's {UID2:#010x}",
          hex(rd(blob, 4)))
    check(rd(blob, 8) == UID3, f"UID3 is the MMP's {UID3:#010x}",
          hex(rd(blob, 8)))
    check(rd(blob, 12) == uid_checksum(KExecutableImageUidValue, UID2, UID3),
          "UID checksum matches")
    hdr = bytearray(blob[:code_off])
    struct.pack_into("<I", hdr, 20, KImageCrcInitialiser)
    check(rd(blob, 20) == crc32_symbian(bytes(hdr)), "header CRC matches")
    flags = rd(blob, 44)
    check(flags & 1 == 0, "KImageDll flag CLEAR (an EXE, not a DLL)", hex(flags))
    check(flags & 0xF0000000 == K_IMAGE_IMP_FMT_PE2, "PE2 import format",
          hex(flags & 0xF0000000))
    check(struct.unpack_from("<H", blob, 122)[0] == 0x1000, "CPU is x86")
    check(rd(blob, 16) == 0x434F5045, "EPOC signature")
    check(rd(blob, 84) == N_PROVIDERS,
          f"{N_PROVIDERS} provider refs (the MMP's five LIBRARY lines)",
          str(rd(blob, 84)))
    check((rd(blob, 56), rd(blob, 60), rd(blob, 64)) == (4096, 1048576, 8192),
          "E32 default heap/stack kept (the MMP sets neither)",
          f"{rd(blob, 56)}/{rd(blob, 60)}/{rd(blob, 64)}")

    print("== no export directory ==")
    check(rd(blob, 88) == 0 and rd(blob, 92) == 0,
          "exportDirOff and exportDirCount are zero",
          f"{rd(blob, 88)}/{rd(blob, 92)}")

    print("== import blocks ==")
    imp_off = rd(blob, 108)
    blocks_n = rd(blob, 84)
    manifest = json.loads((CHUNK / "obj" / "featmgrserver_imports.json")
                          .read_text())
    imports = manifest["imports"]
    providers = []
    total = 0
    size, = struct.unpack_from("<I", blob, imp_off)
    for b in range(blocks_n):
        blk = imp_off + 4 + 8 * b
        name_off, count = struct.unpack_from("<Ii", blob, blk)
        name = blob[imp_off + name_off:imp_off + 4 + size].split(b"\0", 1)[0]
        providers.append((name, count, total))
        total += count
    check([n for n, _, _ in providers] ==
          [pe2_dll_name(k).split(b"\0", 1)[0] for k in PROVIDER_ORDER],
          "blocks name the resident euser/efsrv/estor/ecom/bafl images, in order",
          str([n for n, _, _ in providers]))
    check(sum(c for _, c, _ in providers) == len(imports),
          f"the {len(imports)} recorded imports fill every IAT slot",
          f"{total} vs {len(imports)}")
    per_provider = {k: 0 for k in PROVIDER_ORDER}
    for imp in imports:
        per_provider[imp["provider"]] = per_provider.get(imp["provider"], 0) + 1
    check(all(per_provider[k] > 0 for k in PROVIDER_ORDER),
          "every one of the five providers actually supplies an import",
          str(per_provider))

    tables, absent = {}, {}
    for key, deff in PROVIDER_DEFS.items():
        entries = gb.parse_def(deff)
        tables[key] = {n: o for o, n in entries}
        absent[key] = _absent_ordinals(deff)
    bad = []
    for imp in imports:
        sym, prov, ordinal = imp["symbol"], imp["provider"], imp["ordinal"]
        if tables.get(prov, {}).get(sym) != ordinal:
            bad.append((sym, prov, ordinal, tables.get(prov, {}).get(sym)))
        elif ordinal in absent[prov]:
            bad.append((sym, prov, "ABSENT", ordinal))
    check(bad == [], "every import's ordinal is that symbol's genuine def "
                     "ordinal and not ABSENT", str(bad[:4]))

    iat = [rd(blob, code_off + text_size + 4 * k) for k in range(len(imports))]
    check(iat == [imp["ordinal"] for imp in imports],
          "IAT ordinals match the recorded genuine def ordinals, in order")
    check(text_size == iat_start,
          "codeSize is exactly the IAT end (no export pad, no slack)",
          f"{text_size:#x} vs {iat_start:#x}")

    print("== entry chain: _start -> app_main -> genuine E32Main ==")
    symbols = elf_symbols(ELF.read_bytes())
    start = symbols.get("_start", (None, 0, False))
    check(start[0] == CODE_BASE,
          "the ELF entry _start sits at the code base, which is what the E32 "
          "header's entry offset 0 means", hex(start[0]) if start[0] else "")
    app = symbols.get(APP_MAIN, (None, 0, False))
    main_fn = symbols.get(E32MAIN, (None, 0, False))
    check(app[0] is not None and main_fn[0] is not None,
          "app_main and the genuine E32Main are both linked")
    if app[0] is not None and main_fn[0] is not None:
        target = branch_target(blob, code_off, app[0], app[1], 0xE9)  # jmp rel32
        check(target == main_fn[0] - CODE_BASE,
              "app_main tail-calls E32Main (one trampoline, no logic)",
              f"{target} vs {main_fn[0] - CODE_BASE}")
        check(main_fn[2], "E32Main is a FUNC symbol")
        check(main_fn[1] > 8, f"E32Main has a real body ({main_fn[1]} bytes)",
              str(main_fn[1]))
        main_off = code_off + (main_fn[0] - CODE_BASE)
        calls = set()
        for i in range(main_off, main_off + main_fn[1] - 5):
            if blob[i] == 0xE8:
                rel, = struct.unpack_from("<i", blob, i + 1)
                calls.add(main_fn[0] + (i + 5 - main_off) + rel - CODE_BASE)
        trap = symbols.get(CTRAPCLEANUP_NEW, (None, 0, False))
        check(trap[0] is not None and trap[0] - CODE_BASE in calls,
              "E32Main calls the genuine CTrapCleanup::New import")
    trap_stub = symbols.get("E32MissingExportTrap", (None, 0, False))
    check(trap_stub[0] is None,
          "no export trap target in an EXE (it exports nothing)")

    print("== fail closed: no fabricated feature answer ==")
    stub_manifest = json.loads((CHUNK / "obj" / "featmgrserver_stubs.json")
                               .read_text())
    check(stub_manifest["stubs"] == [],
          "obj/featmgrserver_stubs.json is empty (nothing substitutes a "
          "provider)", str(stub_manifest["stubs"]))
    glue = {p.name for p in mod.get("glue", [])}
    check(glue == set(PORT_GLUE),
          "the only non-upstream translation units are the two named port "
          "glue files", str(sorted(glue)))
    check(all((CHUNK / "imports" / n).is_file() or (CHUNK / n).is_file()
              for n in PORT_GLUE),
          "both port glue files live inside genuine/featmgrserver")
    imported = {imp["symbol"] for imp in imports}
    missing = {k: v for k, v in REGISTRY_DATA_PATH.items() if v not in imported}
    check(missing == {}, "the registry's genuine data path is real imports: "
                         "feature files (estor), plugin enumeration (ecom), "
                         "feature data directories (efsrv)", str(missing))
    # A registry that answered locally would not need any of those; a
    # zero-returning substitute would show up as a stub, and the stub manifest
    # is empty above.
    for cls, member in (("_ZN14CFeatMgrServer", "ConstructLEv"),
                        ("_ZN23CFeatMgrFeatureRegistry", "NewL"),
                        ("_ZN14CFeatMgrServer", "TimerFiredEv")):
        hit = [s for s in symbols if s.startswith(cls) and member in s]
        check(hit != [], f"genuine server code linked: {cls}::{member}")

    digest = hashlib.sha256(blob).hexdigest()
    print(f"== image ==\n  {IMAGE}\n  {len(blob)} bytes  sha256 {digest}")
    return finish()


def _absent_ordinals(path):
    """Ordinals the genuine .def itself marks ABSENT, read from its own text."""
    absent = set()
    for line in Path(path).read_text(errors="replace").splitlines():
        code = line.split(";", 1)[0].strip()
        if not code or code.upper().startswith("EXPORTS") \
                or "ABSENT" not in code:
            continue
        try:
            for ordinal, _ in gb.parse_def_text("EXPORTS\n\t" + code + "\n",
                                                str(path)):
                absent.add(ordinal)
        except ValueError:
            continue
    return absent


def finish():
    if failures:
        print(f"FAIL: {len(failures)} check(s) failed")
        return 1
    print("PASS: genuine FEATMGRSERVER.EXE build contract holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
