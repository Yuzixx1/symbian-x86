#!/usr/bin/env python3
"""r1_s60_volume_manifest_test.py -- static gate for the FAT staging snapshot.

s60stage/volume_manifest.json is a frozen map of every distinct source path
that the two genuine staging harnesses copy onto the FAT volume, paired with
its FAT destination (relative to the volume root ``\\``).  This tool is a
pure file/JSON check:

  * every source listed in the volume manifest exists on this tree;
  * both harnesses still derive their staged sets from the three manifests
    (s60stage/manifest.json, resources/manifest.json, graphics/manifest.json)
    -- their ``_manifest_stage`` / ``_resource_stage`` outputs are compared to
    an independent re-derivation from those manifest files, and their full
    staged sets are compared to the entries tagged for that harness;
  * the manifest-listed images/resources/graphics all appear in the snapshot
    with the right FAT destination;
  * no two distinct sources collide on one FAT destination inside a harness;
  * the recorded counts hold (S60 launch harness = 86, GUI boot harness = 84,
    union = 87).

No QEMU is booted, no FAT image is built, nothing is written, and no project
file other than this tool / the volume manifest is touched.  Importing the two
harness modules only evaluates their module-level staging lists (file reads
plus ``Path.exists``); their ``main()`` is never called.

Exit 0 = PASS, 1 = FAIL.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
VOLUME = PORT / "s60stage" / "volume_manifest.json"
S60_MANIFEST = PORT / "s60stage" / "manifest.json"
RESOURCE_MANIFEST = PORT / "resources" / "manifest.json"
GRAPHICS_MANIFEST = PORT / "graphics" / "manifest.json"


def rel(path):
    return str(Path(path).resolve().relative_to(PORT))


rows = []


def row(name, ok, detail=""):
    ok = bool(ok)
    rows.append(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))
    return ok


def eq(a, b):
    """True when two iterables have exactly the same members."""
    return set(a) == set(b)


def show_diff(a, b):
    a, b = set(a), set(b)
    parts = []
    if a - b:
        parts.append("only-in-first " + ", ".join(map(str, sorted(a - b)[:6])))
    if b - a:
        parts.append("only-in-second " + ", ".join(map(str, sorted(b - a)[:6])))
    return "; ".join(parts) or "sets equal"


# --- independent re-derivation from the three manifests ---------------------
def manifest_images():
    """[(name, abs_source, fat_name)] for every s60stage image whose source
    exists (the harnesses skip only EUSER.DLL, which lives at qemu-port/EUSER).
    """
    man = json.loads(S60_MANIFEST.read_text())
    build = PORT / man.get("build_dir", "genuine/build")
    out = []
    for img in man["images"]:
        src = build / img["file"]
        # Images that do not live under build_dir (e.g. bctestpane) carry a
        # port-relative path in `file`; the harnesses resolve via that fallback.
        if not src.exists():
            alt = PORT / img["file"]
            if alt.exists():
                src = alt
        if src.exists():
            out.append((img["name"], src, img.get("fat_name", img["file"])))
    return out


def manifest_resources():
    man = json.loads(RESOURCE_MANIFEST.read_text())
    out = []
    for key, ent in man.items():
        for kind in ("rsc", "rsg"):
            name = ent.get(kind) if isinstance(ent, dict) else None
            if name and (PORT / "resources" / name).exists():
                # ECOM registration resources override the default \resource\<name>
                # destination via <kind>_fat (see harness _resource_stage()).
                fat = ent.get(kind + "_fat", "resource/" + name)
                out.append((key.upper(), PORT / "resources" / name, fat))
        # Entries carrying a `fat_name` stage under that bare volume-root name
        # instead of \resource (e.g. WSINI.INI at the FAT root).  Mirrors the
        # harnesses' _resource_stage() fat_name branch.
        name = ent.get("file") if isinstance(ent, dict) else None
        fat = ent.get("fat_name") if isinstance(ent, dict) else None
        if name and fat:
            src = PORT / "resources" / name
            if src.exists():
                out.append((key.upper(), src, fat))
    return out


def manifest_graphics():
    man = json.loads(GRAPHICS_MANIFEST.read_text())
    out = []
    for ent in man.get("assets", []):
        out_rel = ent.get("output", "") if isinstance(ent, dict) else ""
        if not out_rel.lower().endswith(".png"):
            continue
        src = PORT / "graphics" / out_rel
        if src.exists():
            out.append((Path(out_rel).stem.upper(), src,
                        "graphics/" + Path(out_rel).name))
    return out


def stage_manifest(manifest_imgs, already):
    """Replicate the harnesses' _manifest_stage dedupe: skip sources already
    staged by the boot/core lists (by resolved path)."""
    out = []
    for name, src, fat in manifest_imgs:
        if str(src.resolve()) in already:
            continue
        already.add(str(src.resolve()))
        out.append((name, src, fat))
    return out


def pairs(entries):
    return {(rel(src), fat) for _, src, fat in entries}


def main():
    print("== r1_s60_volume_manifest_test: static FAT staging snapshot")
    if not VOLUME.exists():
        print("FAIL: missing volume manifest", VOLUME)
        return 1
    doc = json.loads(VOLUME.read_text())
    entries = doc["entries"]
    print(f"volume manifest: {VOLUME.relative_to(PORT)} ({len(entries)} entries)")

    # --- structure ----------------------------------------------------------
    root = (VOLUME.parent / doc["source_root"]).resolve()
    row("source_root resolves to qemu-port/", root == PORT, str(root))
    row("fat_root is the volume root backslash", doc["fat_root"] == "\\",
        repr(doc["fat_root"]))
    row("entry count matches recorded expected count",
        len(entries) == doc["expected_entry_count"],
        f"{len(entries)} vs {doc['expected_entry_count']}")
    keys = [(e["source"], e["fat"]) for e in entries]
    row("no duplicate source->FAT mapping", len(keys) == len(set(keys)),
        f"{len(keys)} entries, {len(set(keys))} unique")
    row("every entry names a harness", all(e.get("harnesses") for e in entries), "")
    bad_dest = [e["fat"] for e in entries
                if e["fat"].startswith("/") or "\\" in e["fat"]]
    row("FAT destinations are relative to the volume root", not bad_dest,
        str(bad_dest[:4]) if bad_dest else "")

    # --- every source exists -------------------------------------------------
    missing = [e["source"] for e in entries if not (PORT / e["source"]).exists()]
    row("every listed source exists", not missing,
        f"{len(entries)} sources" if not missing else f"missing {missing}")
    row("passive data uses \\resource and \\graphics",
        all(e["fat"].startswith(("resource/", "graphics/")) or "/" not in e["fat"]
            for e in entries if "passive-data" in e.get("groups", [])), "")

    # --- the harnesses, as data (importing never runs main/QEMU) -------------
    sys.path.insert(0, str(HERE))
    try:
        import r1_genuine_gui_boot_test as gui
        import r1_genuine_s60_launch_test as s60
    except Exception as exc:                       # noqa: BLE001 - diagnostic
        row("both harness modules import cleanly", False,
            f"{type(exc).__name__}: {exc}")
        return 1
    row("both harness modules import cleanly", True, "module-level staging only")

    gui_staged = (gui.BOOT_STAGE + gui.FIXTURE_STAGE + gui.DLL_STAGE
                  + gui.RESOURCE_STAGE)
    s60_staged = s60.build_staged()
    gui_pairs, s60_pairs = pairs(gui_staged), pairs(s60_staged)

    # --- each harness still matches the frozen snapshot ---------------------
    for tag, got, harness in (("GUI boot harness", gui_pairs, "gui"),
                              ("S60 launch harness", s60_pairs, "s60")):
        want = {(e["source"], e["fat"]) for e in entries if harness in e["harnesses"]}
        row(f"{tag} staged set == volume manifest entries", eq(got, want),
            f"{len(got)} vs {len(want)}; " + show_diff(got, want))

        # FAT-name collision between two distinct sources would be a staging bug.
        names = [name for _, _, name in
                 (gui_staged if harness == "gui" else s60_staged)]
        dupes = sorted({n for n in names if names.count(n) > 1})
        row(f"{tag} has no FAT-destination collision", not dupes,
            str(dupes[:6]) if dupes else f"{len(names)} distinct FAT names")

    # --- still derived from the three manifests -----------------------------
    imgs = manifest_images()
    resources = manifest_resources()
    graphics = manifest_graphics()
    row("s60stage manifest images have sources", bool(imgs), f"{len(imgs)} images")
    row("resources manifest has rsc/rsg sources", bool(resources),
        f"{len(resources)} files")
    row("graphics manifest has PNG sources", bool(graphics),
        f"{len(graphics)} files")

    for tag, mod in (("GUI boot harness", gui), ("S60 launch harness", s60)):
        boot = list(mod.BOOT_STAGE) + list(getattr(mod, "FIXTURE_STAGE", []))
        core = (list(mod.CORE_DLL_STAGE) if hasattr(mod, "CORE_DLL_STAGE")
                else list(mod.DLL_STAGE[:16]))
        boot_core = {str(Path(p).resolve()) for _, p, _ in (boot + core)}
        want_manifest = stage_manifest(list(imgs), set(boot_core))
        if mod is gui:
            # This module ran `DLL_STAGE += _manifest_stage()` at import, so a
            # second call would see everything already staged and return [].
            # The entries that pass added are the non-core tail of DLL_STAGE.
            core_pairs = pairs(core)
            got_manifest = [(l, s, n) for l, s, n in mod.DLL_STAGE
                            if (rel(s), n) not in core_pairs]
        else:
            got_manifest = mod._manifest_stage()   # pure; not consumed at import
        row(f"{tag}: _manifest_stage derives from s60stage/manifest.json",
            eq(pairs(got_manifest), pairs(want_manifest)),
            f"{len(got_manifest)} vs {len(want_manifest)}; "
            + show_diff(pairs(got_manifest), pairs(want_manifest)))

        got_passive = mod._resource_stage()
        want_passive = resources + graphics
        row(f"{tag}: _resource_stage derives from resources/ + graphics/",
            eq(pairs(got_passive), pairs(want_passive)),
            f"{len(got_passive)} vs {len(want_passive)}; "
            + show_diff(pairs(got_passive), pairs(want_passive)))

    # Every manifest-listed image / resource / graphic must be in the snapshot
    # at the FAT name the manifest implies (whether staged via boot/core or the
    # manifest pass), so removing a manifest entry breaks this static test.
    snapshot = {(e["source"], e["fat"]) for e in entries}
    # BOOT_STAGE stages two manifest images under kernel-probed names rather
    # than their manifest file names (estart_.E32 -> ESTART.E32, etshell_.E32
    # -> ESHELL.E32); take the rename map from the harness itself.
    boot_rename = {rel(src): name for _, src, name in gui.BOOT_STAGE}
    for label, group in (("s60stage images", imgs),
                         ("resource files", resources),
                         ("graphics files", graphics)):
        want = {(rel(src), boot_rename.get(rel(src), fat)) for _, src, fat in group}
        row(f"volume manifest covers every {label}", want <= snapshot,
            f"{len(want)} expected; " + show_diff(want, snapshot & want))

    # --- counts -------------------------------------------------------------
    reported = doc["harnesses"]["reported_dry_run_count"]
    row("reported dry-run count == S60 launch harness count",
        reported == len(s60_pairs), f"{reported} vs {len(s60_pairs)}")
    row("GUI boot harness count == recorded count",
        len(gui_pairs) == doc["harnesses"]["r1_genuine_gui_boot_test.py"],
        f"{len(gui_pairs)} vs {doc['harnesses']['r1_genuine_gui_boot_test.py']}")
    union = pairs(gui_staged) | pairs(s60_staged)
    row("snapshot == union of both harness staged sets", union == snapshot,
        f"{len(union)} union vs {len(snapshot)} snapshot; "
        + show_diff(union, snapshot))

    failed = rows.count(False)
    print(f"\n{len(rows) - failed} PASS, {failed} FAIL")
    print("RESULT: " + ("FAIL" if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
