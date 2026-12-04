#!/usr/bin/env python3
"""build_clocka.py -- build the CLOCKA.DLL anim-dll shim `genuine/build/CLOCKA.DLL`.

Why this file exists
--------------------
CEikonEnv::ConstructL's last step, InitInfoMsgL() -> CEikMsgWin::ConstructL
-> CEikonEnv::ClockDllL() (EIKENV.CPP:1680), loads the LAF-named clock anim
DLL "Z:\\SYSTEM\\LIBS\\CLOCKA.DLL" (uiklaf/src/lafenv.cpp:895-902) into the
window server and leaves with the loader's error when the load fails.  The
measured cdlecore1 boot dies exactly there (User::Leave(-1) at
CEikonEnv::ClockDllL()+0x5d), before EIKSRVS publishes !EikAppUiServer.

The genuine 5800 ROM carries ClockA.dll (SYM.ROM Sys\\Bin\\ClockA.dll,
uid2 0x10003b22, uid3 0x10000196) but it is an ARM image; no upstream clone
carries CLOCKA's source.  This builder therefore produces a minimal x86
anim DLL that satisfies the genuine WSERV-side contract
(CWsAnimDll::LoadL, genuine/wserv/src/SERVER/ANIMDLL.CPP:853-876):

    RLibrary::Load succeeds  -> staged at C:\\system\\libs\\clocka.dll by the
                                harness; the port's Z:->C: bridge resolves
                                the LAF name against it
    uid[1] == 0x10003B22     -> KWservAnimDllUid (W32ADLL.H
                                KWservAnimDllUidValue16), the UID the real
                                CLOCKA.DLL carries (read off the ROM image)
    ordinal 1               -> CreateCAnimDllL, the factory WSERV casts to
                                CreateCAnimDll (SERVER/w32cmd.h:74) and
                                calls; it returns a genuine-interface
                                CAnimDll whose CreateInstanceL leaves
                                KErrNotSupported (never requested on this
                                port: RMessageWindow, the only client in
                                the chain, is a link stub)

What is built, and from where
------------------------------
| item    | source |
|---------|--------|
| module  | `genuine/clocka/src/clocka.cpp` -- port shim implementing the genuine `CAnimDll` interface (W32ADLL.H:1062) |
| exports | `genuine/clocka/inc/clocka_u.def` -- ordinal 1 only, matching the genuine image's positional export directory |
| UIDs    | uid2 0x10003B22 / uid3 0x10000196, read off the genuine ROM image `Sys\\Bin\\ClockA.dll` |
| headers | kernelhwsrv EKA include (read-only) + genuine/uikon/inc w32adll.h/w32std.h/bitstd.h |

Pipeline (inherited, not re-invented)
-------------------------------------
  * compile flags / define set / include roots / CODE_BASE / link script /
    `parse_def`                                   -- tools/genuine_build.py
  * PE2 image with N provider import blocks       -- genuine/pack_multi.py
  * export directory patch, DLL UID/flags/CRC     -- build_hal.py's sequence
  * validation                                    -- tools/e32read.py

Positional export verification: the export directory is a flat array
indexed by `ordinal - 1`; ordinal 1 must resolve to the linked
`CreateCAnimDllL` symbol, re-read from the finished image bytes.

Usage (from qemu-port/):
  python3 genuine/clocka/build_clocka.py
"""
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/clocka
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent                              # <repo>
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
UIKON_INC = PORT / "genuine" / "uikon" / "inc"   # w32adll.h / w32std.h / bitstd.h

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/link script)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

OUT_NAME = "CLOCKA.DLL"
# uid2/uid3 of the genuine 5800 ROM image Sys\Bin\ClockA.dll (read with
# tools/rom_extract.py; uid2 == KWservAnimDllUid is what CWsAnimDll::LoadL
# checks).  uid1 is the standard dynamic-library UID, written by the packer.
UID2, UID3 = 0x10003B22, 0x10000196
DEF = HERE / "inc" / "clocka_u.def"
SRC = HERE / "src" / "clocka.cpp"
OBJ = HERE / "obj"
OUT = PORT / "genuine" / "build"

INCLUDES = list(gb.GENUINE_INCLUDES) + [UIKON_INC]

# The shim's only external calls are EUSER (User::Leave 649, User::AllocL
# 651 through new(ELeave), CBase::~CBase 2124-2126, User::Free 644 through
# operator delete) -- all bound as real PE2 import slots against
# kernelhwsrv bx86gcc/euseru.def at load time, exactly as EIKSRVUI.DLL's
# euser imports are bound inside EIKSRVS.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
]

CODE_BASE = gb.CODE_BASE
IAT_ALIGN = 16
K_IMAGE_FLAG_DLL = KImageDll


def run(*args, **kw):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)             # host cc1plus has its own
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env, **kw)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def compile_one(src, obj, extra_flags=()):
    src = Path(src)
    cc = "gcc" if src.suffix in (".c", ".S", ".s") else "g++"
    cmd = [cc] + list(gb.COMPILE_FLAGS) + list(extra_flags)
    cmd += [f"-I{i}" for i in INCLUDES]
    cmd += [f"-D{d}" for d in gb.GENUINE_DEFINES]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")
    return obj


def symbols(*objs, undefined=False):
    flag = "-u" if undefined else "--defined-only"
    r = run("nm", flag, *objs)
    return {line.split()[-1] for line in r.stdout.splitlines()
            if line.strip() and not line.endswith(":")}


def elf_symbols(blob):
    """{name: (value, shndx)} from an ELF32-i386 symbol table."""
    shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, shoff + i * shentsize)
                for i in range(shnum)]
    out = {}
    for sec in sections:
        if sec[1] != 2:                          # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                out[name] = (value, shndx)
    return out


def text_end(elf):
    """End offset (from CODE_BASE) of .text, which folds .rodata in link_dll.ld."""
    blob = elf.read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, shstr = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, shoff + i * shentsize)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections
                if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


# A DLL's code is reached through its export table, never through the E32
# header entry, so the entry is a bare `ret` inside .text.start.
ENTRY_STUB = """/* Generated by build_clocka.py: DLL entry stub. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_HEADER = """/* Generated by build_clocka.py: PE2 import thunks, one per IAT slot. */
.section .text
"""


def provider_tables():
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        tables.append((key, {name: ordinal for ordinal, name in gb.parse_def(deff)}))
    return tables


def build():
    OBJ.mkdir(parents=True, exist_ok=True)
    if not SRC.exists():
        raise SystemExit(f"missing source: {SRC}")

    print(f"[clocka] compile {SRC.name}", flush=True)
    # newdelete.cpp is the port's proven bridge for GCC's global
    # new/delete emissions (_ZdlPv etc., which no genuine EABI def names);
    # it routes them onto the genuine EUSER heap API (User::Alloc/Free).
    objs = [compile_one(SRC, OBJ / "clocka.o"),
            compile_one(PORT / "genuine" / "uikon" / "imports" / "newdelete.cpp",
                        OBJ / "clocka_newdelete.o")]

    defined = symbols(*objs)
    undef = symbols(*objs, undefined=True) - defined
    providers = provider_tables()
    order = {key: index for index, (key, _) in enumerate(providers)}

    imports, unbound = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":                     # libgcc
            continue
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unbound.append(sym)
    imports.sort(key=lambda item: (order[item[1]], item[0]))
    print(f"[clocka] undefined={len(undef)} imports={len(imports)} "
          f"unbound={len(unbound)}")
    for sym in unbound:
        print(f"    {sym}")
    if unbound:
        raise SystemExit(f"[clocka] unresolved symbols with no provider and "
                         f"no shim: {unbound[:8]}")

    # -- exports: clocka_u.def, positional ---------------------------------
    exports = gb.parse_def(DEF)
    ordinals = [o for o, _ in exports]
    if ordinals != list(range(1, len(ordinals) + 1)):
        raise SystemExit(f"[clocka] {DEF.name} is not contiguous from 1: {ordinals}")
    missing = [(o, n) for o, n in exports if n not in defined]
    if missing:
        raise SystemExit(f"[clocka] exports with no source: {missing}")

    pad = OBJ / "clocka_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = compile_one(pad, OBJ / "clocka_export_pad.o")

    entry_obj = write_asm(OBJ / "clocka_entry.S", ENTRY_STUB)
    thunks = [THUNK_HEADER]
    for sym, _, _ in imports:
        thunks.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                      f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunks.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / "clocka_thunks.S", "".join(thunks))

    blocks = []
    for _, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = [entry_obj] + list(objs) + [thunk_obj, pad_obj]
    print("[clocka] import blocks: " + (", ".join(f"{k}:{len(v)}" for k, v in blocks)
                                        or "none"))

    pass1 = OBJ / "clocka_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] \
        + [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit("[clocka] pass1 link failed")
    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[clocka] text end {text_end(pass1):#x} -> IAT {iat_start:#x} "
          f"({len(imports)} slot(s), ends {iat_start + 4 * len(imports):#x})")

    elf = OBJ / "clocka.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit("[clocka] final link failed")

    symtab = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, name in exports:
        if name not in symtab:
            raise SystemExit(f"[clocka] export {ordinal} {name}: not in the linked ELF")
        target = symtab[name][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[clocka] export {ordinal} {name} at code+{target:#x} "
                             f"outside the code region [0,{iat_start:#x})")
        targets.append(target)
    export_dir_off = symtab["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit("[clocka] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=UID3))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, UID2, UID3,
                     uid_checksum(KDynamicLibraryUidValue, UID2, UID3))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | K_IMAGE_FLAG_DLL)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96, max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / OUT_NAME
    out.write_bytes(blob)
    print(f"[clocka] exports={len(targets)} at code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")

    (OBJ / "clocka_exports.json").write_text(json.dumps({
        "image": str(out), "def": str(DEF),
        "exports": [{"ordinal": o, "symbol": n, "code_offset": t}
                    for (o, n), t in zip(exports, targets)],
        "imports": [{"symbol": s, "provider": p, "ordinal": o}
                    for s, p, o in imports],
        "import_blocks": [{"provider": k, "count": len(v)} for k, v in blocks],
        "iat_start": iat_start, "export_dir_offset": export_dir_off,
    }, indent=1) + "\n")
    return out, exports, targets, imports


def verify(out, exports, targets, imports):
    """Re-read the finished image and re-check it positionally, from bytes."""
    blob = out.read_bytes()
    ok = True
    exp_off, exp_n = struct.unpack_from("<II", blob, 88)
    code_off, = struct.unpack_from("<I", blob, 100)
    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    if exp_n != len(exports):
        print(f"FAIL export count {exp_n} != {len(exports)}"); ok = False
    else:
        print(f"PASS export count {exp_n} (clocka_u.def, contiguous)")
    if (uid1, uid2, uid3) != (KDynamicLibraryUidValue, UID2, UID3):
        print(f"FAIL uids {uid1:#x} {uid2:#x} {uid3:#x}"); ok = False
    else:
        print(f"PASS uids {uid1:#x}/{uid2:#x}/{uid3:#x} "
              f"(uid2 = KWservAnimDllUid, uid3 = ROM ClockA.dll)")
    got = list(struct.unpack_from("<" + "I" * exp_n, blob, exp_off)) if exp_n else []
    if got != list(targets):
        print("FAIL export directory differs from the .def order"); ok = False
    else:
        print("PASS export directory is positional: slot 1 = CreateCAnimDllL")
    if exp_n >= 1:
        by_ord = {o: n for o, n in exports}
        if by_ord.get(1) != "CreateCAnimDllL":
            print(f"FAIL ordinal 1: {by_ord.get(1)} != CreateCAnimDllL"); ok = False
        else:
            print("PASS ordinal 1 is CreateCAnimDllL, the factory "
                  "CWsAnimDll::LoadL casts and calls (ANIMDLL.CPP:870-872)")
    for sym, provider, ordinal in imports:
        if provider != "euser":
            print(f"FAIL import provider {provider} for {sym}"); ok = False
    if imports:
        print(f"PASS {len(imports)} PE2 import slot(s) from EUSER ordinals: "
              + ", ".join(f"{o}:{s}" for s, _, o in imports))
    # The loader must be able to validate and load it at all.
    v = subprocess.run([sys.executable, str(TOOLS / "e32read.py"), str(out)],
                       capture_output=True, text=True,
                       env={k: v for k, v in os.environ.items()
                            if k != "LD_LIBRARY_PATH"})
    print(v.stdout.strip())
    if v.returncode:
        ok = False
    return ok


def main():
    out, exports, targets, imports = build()
    ok = verify(out, exports, targets, imports)
    if not ok:
        raise SystemExit("[clocka] verification FAILED")
    print(f"[clocka] OK -> {out}")


if __name__ == "__main__":
    main()
