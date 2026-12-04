#!/usr/bin/env python3
"""build_plasmashell.py -- build PLASMASHELL.E32, a genuine-API desktop shell.

The app is the port's guifixture shape (the EIKSTART.CPP:38-127 environment
sequence performed directly against genuine WS32/FBSCLI/BITGDI exports, see
genuine/guifixture/guifixture_app.cpp) rendering the genuine S60 5th Edition
phone UI (360x640 logical layout, letterbox-scaled to the framebuffer):

    E32Main -> CTrapCleanup -> CPlasmaShell::ConstructL
        RWsSession::Connect            (WS32 70)
        RFbsSession::Connect           (FBSCLI 41)
        CWsScreenDevice::Construct     (WS32 184/185: geometry + font store)
        CFbsBitmap::Create             (FBSCLI 26:  desktop bitmap)
        CFbsBitmapDevice::NewL         (BITGDI 44) + CreateContext (BITGDI 14)
        ComposePhoneUI: status pane / idle grid / CBA bar via CFbsBitGc
        CFbsScreenDevice::NewL         (BITGDI 56) + CreateContext (BITGDI 14)
        CFbsBitGc::BitBlt              (direct screen draw)
    CPlasmaShell::Run                  (CPeriodic re-blit, bounded lifetime)

PORT CONSTRAINT: CWindowGc::Activate faults with PD-KernelPF in this port, so
PLASMASHELL never creates an RWindow/RWindowGroup/CWindowGc -- the desktop is
drawn into a CFbsBitmap by a CFbsBitGc and put on the framebuffer by a
CFbsScreenDevice/CFbsBitGc direct draw.

Build pipeline (the same one genuine/bctestpane/build_bctestpane.py and
genuine/guifixture/build_guifixture.py use):

  1. compile src/plasma_shell.cpp with the port's proven genuine flags
     (tools/genuine_build.py's define set) and the force-included prefix
     header, against a case-folded include tree.
  2. link pass 1 with --unresolved-symbols=ignore-all, collect `nm -u`, and
     resolve every undefined symbol against the genuine EABI defs below.
     A symbol absent from every def fails the build -- there are no link
     stubs here, so no unavailable path is silently swallowed (fail closed).
  3. no import may land on an export slot a provider chunk filled with a
     missing-export trap (checked against the packed image itself).
  4. one call thunk per import (jmp through the PE2 IAT slot), link pass 2 to
     measure the true .text end, place the IAT, final link.
  5. pack with genuine/pack_multi.py (one import block per provider, genuine
     ordinals, genuine EPOCSTACKSIZE 0x10000) and validate with
     tools/e32read.py.

Reads only: kernelhwsrv/ and upstream-symbian/ are never written.  Every
output stays inside genuine/desktop/.  Nothing is staged: no boot list, no
manifest, no variant file names this image.  QEMU is NOT run here.

Usage (from qemu-port/genuine/desktop/):
  env -u LD_LIBRARY_PATH python3 build_plasmashell.py
"""
import os
import re
import shlex
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parents[1]
REPO = PORT.parent
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
KH = REPO / "kernelhwsrv"
UP = REPO / "upstream-symbian"
GRAPHICS = UP / "oss.FCL.sf.os.graphics"

OBJ = HERE / "obj"
OUT = HERE / "PLASMASHELL.E32"

# Own UID3 in the 0x2xxxxxxx test range, verified unused anywhere in the tree
# (guifixture's comment on FIXTURE_UID3 explains why a bare UID3 matters: the
# kernel shell's single-owner guard refuses an already-running UID).
APP_UID3 = 0x2A5A5001

SOURCES = [
    HERE / "src" / "plasma_shell.cpp",
]

# (provider key, genuine EABI def) -- resolution order.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    # efsrv: RFs/RFile -- the desktop loads the genuine Symbian asset pack
    # (resources/desktop/symbian_assets.raw) off the FAT volume at runtime.
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("ws32", GRAPHICS / "windowing" / "windowserver" / "eabi" / "WS322U.DEF"),
    ("fbscli", GRAPHICS / "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF"),
    ("bitgdi", GRAPHICS / "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF"),
    ("gdi", GRAPHICS / "graphicsdeviceinterface" / "gdi" / "eabi" / "GDI2U.def"),
]

sys.path.insert(0, str(PORT / "tools"))
import genuine_build as gb  # noqa: E402  (the proven genuine flag/define set)

DEFS = list(gb.GENUINE_DEFINES)

INCS = [
    # the case-folded tree built from the roots below (obj/inc_gen)
    None,   # filled in after INC_GEN is defined
    # this app's own headers
    HERE / "imports",
    # prepared case-folded include roots the gdi/uikon chunks maintain
    PORT / "genuine" / "gdi" / "inc",
    PORT / "genuine" / "gdi" / "imports" / "inc",
    PORT / "genuine" / "uikon" / "inc",
    PORT / "genuine" / "uikon" / "imports" / "inc",
    PORT / "genuine" / "appfw" / "imports" / "inc",
    # genuine component headers the shell includes directly
    GRAPHICS / "windowing" / "windowserver" / "inc",
    GRAPHICS / "fbs" / "fontandbitmapserver" / "inc",
    GRAPHICS / "graphicsdeviceinterface" / "bitgdi" / "inc",
    GRAPHICS / "graphicsdeviceinterface" / "gdi" / "inc",
    # base + absent-library declarations
    EKA / "include",
    KH / "userlibandfileserver" / "fileserver" / "inc",
    KH / "userlibandfileserver" / "domainmgr" / "inc",
    PORT / "build" / "export",
    PORT / "inc",
    PORT / "variant",
]

FLAGS = ["-m32", "-march=i486", "-Os", "-ffreestanding", "-nostdlib",
         "-fno-pic", "-fno-pie", "-fno-builtin", "-fno-stack-protector",
         "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics",
         "-mpreferred-stack-boundary=2", "-fno-common",
         "-freg-struct-return",
         "-fshort-wchar",
         # genuine TUid brace init; genuine "extra qualification" spellings
         "-Wno-narrowing", "-fpermissive", "-w"]

CODE_BASE = 0x400000
IAT_ALIGN = 16
STACK_SIZE = "0x10000"   # genuine MMP EPOCSTACKSIZE

INC_GEN = OBJ / "inc_gen"
INCS[0] = INC_GEN


# The genuine Symbian asset pack produced by make_symbian_assets.py (provenance
# verified there against the pinned upstream SVGs): raw 32bpp 0xAARRGGBB pixels
# plus a text index.  The build stages a copy next to PLASMASHELL.E32 (the
# boot harness stages it at the FAT root as \\SYMBIAN_ASSETS.RAW) and embeds a
# fallback copy of the index in the image, so the shell still finds the asset
# offsets when only the raw file is staged.
ASSETS_RAW_SRC = PORT / "resources" / "desktop" / "symbian_assets.raw"
ASSETS_IDX_SRC = PORT / "resources" / "desktop" / "symbian_assets.idx"
ASSETS_RAW_DST = HERE / "symbian_assets.raw"
ASSETS_IDX_DST = HERE / "symbian_assets.idx"
ASSETS_IDX_HDR = INC_GEN / "symbian_assets_idx.h"


def stage_assets():
    """Copy the genuine asset pack + index next to PLASMASHELL.E32 and emit
    the embedded fallback index header (obj/symbian_assets_idx.h)."""
    if not ASSETS_RAW_SRC.is_file() or not ASSETS_IDX_SRC.is_file():
        raise SystemExit(
            "asset pack missing: run genuine/desktop/tools/"
            "make_symbian_assets.py first (%s / %s)" % (ASSETS_RAW_SRC,
                                                        ASSETS_IDX_SRC))
    import shutil
    shutil.copy2(ASSETS_RAW_SRC, ASSETS_RAW_DST)
    shutil.copy2(ASSETS_IDX_SRC, ASSETS_IDX_DST)
    entries = []
    for ln in ASSETS_IDX_SRC.read_text().splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        fields = ln.split()
        if len(fields) != 5:
            raise SystemExit("bad asset index line: %r" % ln)
        name, off, size, w, h = fields
        if len(name) > 47:
            raise SystemExit("asset name too long: %r" % name)
        entries.append((name, int(off), int(size), int(w), int(h)))
    if not entries:
        raise SystemExit("empty asset index")
    with ASSETS_IDX_HDR.open("w") as f:
        f.write("// Generated by genuine/desktop/build_plasmashell.py from\n"
                "// %s (genuine Symbian asset index).\n"
                "#ifndef __SYMBIAN_ASSETS_IDX_H__\n"
                "#define __SYMBIAN_ASSETS_IDX_H__\n\n"
                "struct SAssetDef\n"
                "    {\n"
                "    const char* iName;\n"
                "    int iOffset;\n"
                "    int iSize;\n"
                "    int iW;\n"
                "    int iH;\n"
                "    };\n\n"
                "static const SAssetDef KEmbeddedAssets[] =\n"
                "    {\n" % ASSETS_IDX_SRC)
        for name, off, size, w, h in entries:
            f.write('    { "%s", %d, %d, %d, %d },\n' % (name, off, size, w, h))
        f.write("    };\n\n"
                "static const int KEmbeddedAssetCount =\n"
                "    sizeof(KEmbeddedAssets) / sizeof(KEmbeddedAssets[0]);\n\n"
                "#endif // __SYMBIAN_ASSETS_IDX_H__\n")
    print("staged %s (%d bytes, %d assets)" % (ASSETS_RAW_DST,
                                               ASSETS_RAW_DST.stat().st_size,
                                               len(entries)))


def build_include_tree():
    """Flatten the include roots into a case-folded symlink tree.

    The genuine headers include each other with mixed-case quoted spellings
    (<gdi.h> vs GDI.H), the same mechanism genuine/uikon/build_uikon.py uses.
    """
    INC_GEN.mkdir(parents=True, exist_ok=True)
    files = []
    for d in INCS[1:]:
        if d.is_dir():
            files += sorted(d.iterdir(), key=lambda p: p.name)
    for f in files:
        if not f.is_file() or f.is_symlink():
            continue
        for alias in (f.name, f.name.lower(), f.stem + f.suffix.lower(),
                      f.stem.lower() + f.suffix, f.stem.lower() + f.suffix.lower(),
                      f.stem.upper() + f.suffix.upper()):
            link = INC_GEN / alias
            if not link.exists() and not link.is_symlink():
                try:
                    link.symlink_to(f.resolve())
                except FileExistsError:
                    pass
                except OSError:
                    pass


def run(*args, **kw):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)   # harness libstdc++ breaks host cc1plus
    echo = kw.pop("echo", True)
    if echo:
        print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    return subprocess.run([str(a) for a in args], **kw, env=env)


def parse_def(path):
    """name -> 1-based ordinal from a genuine EABI def file."""
    table = {}
    for ln in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*(\S+)\s+@\s*(\d+)", ln)
        if m:
            table[m.group(1)] = int(m.group(2))
    return table


def trapped_exports():
    """image stem -> {symbol names} the chunk filled with a missing-export trap.

    Every genuine chunk build records the export slots it could not implement
    in <chunk>/obj/<image>_traps.json (a `push <ordinal>; jmp
    E32MissingExportTrap` stub).  Importing one of those slots would load fine
    and panic on first call, so the build refuses them.
    """
    table = {}
    for path in sorted((PORT / "genuine").glob("*/obj/*_traps.json")):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        names = {t["name"] for t in data.get("trapped", []) if "name" in t}
        if names:
            image = path.name[: -len("_traps.json")]
            table.setdefault(image, set()).update(names)
    return table


import json  # noqa: E402  (used by trapped_exports)


def provider_image(key):
    """The resident image that will serve a provider block at load time."""
    if key == "euser":
        return REPO / "EUSER.DLL"          # prebuilt genuine EUSER (never rebuilt)
    return PORT / "genuine" / "build" / f"{key.upper()}.DLL"


def export_slot_is_trap(image, ordinal):
    """True when the image's export ordinal holds the missing-export trap.

    The chunk builds fill an unimplementable export slot with
    `push <ordinal>; jmp E32MissingExportTrap`, so the export directory entry
    for such an ordinal points at exactly that 10-byte sequence.  This is the
    authoritative check: it reads the packed image, not the build bookkeeping.
    Returns None when the image layout cannot be read (e.g. a genuine prebuilt
    image that predates this packer).
    """
    blob = image.read_bytes()
    try:
        exp_off, exp_n = struct.unpack_from("<Ii", blob, 88)
        code_off, = struct.unpack_from("<I", blob, 100)
    except struct.error:
        return None
    if not exp_off or not 0 < ordinal <= exp_n or exp_off + 4 * ordinal > len(blob):
        return None
    tgt, = struct.unpack_from("<i", blob, exp_off + 4 * (ordinal - 1))
    at = code_off + tgt
    head = blob[at:at + 10]
    if len(head) != 10:
        return None
    return (head[0] == 0x68 and head[5] == 0xE9
            and struct.unpack_from("<I", head, 1)[0] == ordinal)


def text_end(elf):
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections
                if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def main():
    OBJ.mkdir(parents=True, exist_ok=True)
    build_include_tree()
    stage_assets()

    objs = []
    for src in SOURCES:
        dst = OBJ / f"{src.stem}.o"
        cmd = ["g++"] + FLAGS
        cmd += [f"-D{d}" for d in DEFS] + [f"-I{p}" for p in INCS]
        cmd += ["-include", str(HERE / "imports" / "plasma_prefix.h")]
        cmd += ["-x", "c++", "-c", str(src), "-o", str(dst)]
        if run(*cmd, echo=False).returncode:
            raise SystemExit(f"compile failed: {src}")
        print(f"compiled {src.name}", flush=True)
        objs.append(dst)

    start_obj = OBJ / "start.o"
    if run("gcc", "-m32", "-c", str(PORT / "user" / "start.S"),
           "-o", str(start_obj), echo=False).returncode:
        raise SystemExit("start.S compile failed")

    link_script = HERE / "link_plasmashell.ld"
    pass1 = OBJ / "plasmashell_pass1.elf"
    if run("ld", "-m", "elf_i386", "--emit-relocs", "-T", str(link_script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1),
           str(start_obj), *map(str, objs), libgcc(), echo=False).returncode:
        raise SystemExit("pass1 link failed")

    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"genuine def missing for provider {key}: {deff}")
        tables.append((key, parse_def(deff)))

    nm = run("nm", "-u", str(pass1), capture_output=True, text=True, echo=False)
    undef = sorted({ln.split()[-1] for ln in nm.stdout.splitlines() if ln.strip()})
    # No import may land on an export slot the provider chunk could not
    # implement: those slots hold `push <ordinal>; jmp E32MissingExportTrap`
    # stubs, which load fine and panic on first call.  A def can name a slot a
    # chunk later trapped, so a trapped slot is skipped and the next def that
    # has the symbol and really implements it wins.
    traps = trapped_exports()
    imports, unknown, moved = [], [], []
    for sym in undef:
        for key, table in tables:
            if sym not in table:
                continue
            if sym in traps.get(key, ()):
                moved.append((sym, key))
                continue
            imports.append((sym, key, table[sym]))
            break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (next(k for k, _ in tables if k == i[1]), i[0]))
    providers = sorted({p for _, p, _ in imports})
    print(f"imports={len(imports)} from {len(providers)} provider(s) "
          f"{providers} unknown={len(unknown)}", flush=True)
    for sym, key in moved:
        print(f"    skipped trapped {key}:{sym}", flush=True)
    for key, _ in tables:
        n = sum(1 for _, p, _ in imports if p == key)
        if n:
            print(f"    {key}: {n}", flush=True)
            print(f"        def {dict(PROVIDER_DEFS)[key]}", flush=True)
    if unknown:
        msg = ("fail closed: unresolved symbols absent from every genuine def "
               "(or only present as trapped slots): "
               + ", ".join(unknown[:12]))
        raise SystemExit(msg)

    for key in providers:
        image = provider_image(key)
        if key == "euser":
            print(f"    bind {key:<9} <- {image}  (prebuilt genuine EUSER; "
                  f"never rebuilt, so no trap table)", flush=True)
        else:
            print(f"    bind {key:<9} <- {image}", flush=True)

    # Authoritative slot check: every ordinal this image will load must point
    # at real code in the provider image, never at a missing-export trap.
    checked = trapped_images = 0
    for sym, key, ordinal in imports:
        if key == "euser":
            continue          # genuine prebuilt EUSER: no chunk, no traps
        verdict = export_slot_is_trap(provider_image(key), ordinal)
        if verdict is None:
            continue
        checked += 1
        if verdict:
            trapped_images += 1
            print(f"    TRAP slot {key}:{ordinal} {sym}", flush=True)
    if trapped_images:
        raise SystemExit(f"fail closed: {trapped_images} import slot(s) point "
                         f"at missing-export traps in the resident images")
    print(f"    verified {checked} export slot(s) are real code "
          f"(0 traps)", flush=True)

    from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS
    if len(providers) > K_MAX_IMPORT_DLLS or len(imports) > K_MAX_IMPORT_SLOTS:
        msg = (f"fail closed: {len(providers)} provider blocks / {len(imports)} "
               f"slots exceed the loader caps "
               f"(KE32MaxImportDlls={K_MAX_IMPORT_DLLS}, "
               f"KE32MaxImportSlots={K_MAX_IMPORT_SLOTS})")
        raise SystemExit(msg)

    # One call thunk per import: genuine code calls the thunk (R_386_PC32);
    # the thunk jumps through the PE2 IAT slot, which the loader overwrites
    # with the provider's genuine export address.
    thunks = OBJ / "plasmashell_thunks.S"
    with thunks.open("w") as f:
        f.write("/* Generated by genuine/desktop/build_plasmashell.py: "
                "PE2 import thunks. */\n.section .text\n")
        for sym, _, _ in imports:
            f.write(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
        f.write('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = OBJ / "plasmashell_thunks.o"
    if run("gcc", "-m32", "-c", str(thunks), "-o", str(thunk_obj),
           echo=False).returncode:
        raise SystemExit("thunk asm failed")

    pass2 = OBJ / "plasmashell_pass2.elf"
    if run("ld", "-m", "elf_i386", "--emit-relocs", "-T", str(link_script),
           "--unresolved-symbols=ignore-all", "-o", str(pass2),
           str(start_obj), *map(str, objs), str(thunk_obj), libgcc(),
           echo=False).returncode:
        raise SystemExit("pass2 link failed")
    iat_start = (text_end(pass2) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"pass2 text end {text_end(pass2):#x} -> IAT at {iat_start:#x}",
          flush=True)

    final = OBJ / "plasmashell.elf"
    link2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(link_script),
             "-o", str(final)]
    for k, (sym, _, _) in enumerate(imports):
        link2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    link2 += [str(start_obj), *map(str, objs), str(thunk_obj), libgcc()]
    if run(*link2, echo=False).returncode:
        raise SystemExit("final link failed")

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    spec = ";".join(f"{key}:{','.join(str(o) for o in ords)}"
                    for key, ords in blocks)
    if run("python3", PORT / "genuine" / "pack_multi.py", str(final), str(OUT),
           "--iat-start", hex(iat_start), "--uid3", hex(APP_UID3),
           "--imports", spec,
           # Genuine MMP sets EPOCSTACKSIZE 0x10000; match it here.  The LFB
           # bridge needs a 1024x768x32 user frame (~3 MiB), above the default
           # 1 MiB E32 heap ceiling, so raise the ceiling like DOOM does.
           "--stack-size", STACK_SIZE,
           "--heap-max", "0x1000000").returncode:
        raise SystemExit("pack failed")
    if run("python3", PORT / "tools" / "e32read.py", str(OUT)).returncode:
        raise SystemExit("E32 validation failed")

    with (HERE / "plasmashell_imports.txt").open("w") as f:
        f.write("# provider ordinal symbol (IAT slot order)\n")
        for sym, provider, ordinal in imports:
            f.write(f"{provider} {ordinal} {sym}\n")
    print(f"RESULT: {OUT} ({OUT.stat().st_size} bytes, {len(imports)} imports "
          f"from {len(blocks)} provider(s))")


if __name__ == "__main__":
    main()
