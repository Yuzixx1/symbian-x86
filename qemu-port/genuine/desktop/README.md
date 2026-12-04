# PLASMASHELL.E32 desktop — rebuild, build, harness, probes

Commands run from `qemu-port/`. Read-only toward `kernelhwsrv/` and `upstream-symbian/`; outputs stay in `qemu-port/`.
## 1. Rebuild the asset pack (needs Pillow + cairosvg)
    env -u LD_LIBRARY_PATH python3 genuine/desktop/tools/make_symbian_assets.py
Verifies each source repo HEAD and every SVG SHA-256 pin, then writes
`resources/desktop/symbian_assets.raw` (32bpp 0xAARRGGBB LFB) and `.idx`;
fails hard on any pin mismatch.

## 2. Build PLASMASHELL.E32
    cd genuine/desktop && env -u LD_LIBRARY_PATH python3 build_plasmashell.py
Compiles `src/plasma_shell.cpp`, fail-closed resolves every undefined symbol
against genuine EABI defs, packs via `genuine/pack_multi.py`. Validate with
`python3 tools/e32read.py PLASMASHELL.E32`.

## 3. Run the main harness
    python3 tools/r1_plasma_desktop_test.py [--dry-run]
Boots headless QEMU under the `qemu-port/.sybian/qemu-slot.lock` flock, types
`PLASMASHELL.E32` at the `C:/>` ESHELL prompt, requires all five `PLASMA:`
markers (asset file loaded / status pane / menu grid / softkey bar / phone UI
on framebuffer), screendumps to `/tmp/opencode/plasma_desktop.png`, probes the
submenu (Enter/Esc). Exit 0 = all gates pass.

## 4. Probes
Idle enter/leave: `python3 tools/r1_plasma_idle_probe.py` (F1 -> idle,
screendump, F2 -> main; `--dry-run` prints the plan). Navigation stress:
`python3 tools/r1_plasma_nav_stress.py` (20 arrows, 5 Enter/Backspace pairs,
3 F1/F2 pairs; asserts no FAULT/PANIC, >=10 markers). Pixel metrics:
`python3 tools/plasma_idle_compare.py [REF_PATH] [OUR_PATH]`.

## 5. Key mapping (HandleKey in genuine/desktop/src/plasma_shell.cpp)
Arrows (`ESC [ A..D` over serial) or WASD move focus; Enter opens the
highlighted item / toggles a settings row / picks an Options row; Backspace
or Esc goes back one level (on idle, back to main); F1 (`ESC O P`) enters the
idle screen (on idle, opens the Options stub); F2 (`ESC O Q`) returns to main;
`O` opens Options, `R` resets settings, `Q` quits.

## 6. Provenance (honest)
Genuine Symbian sources, SHA-256-pinned in `make_symbian_assets.py`: the S60
5th "haze" skin SVGs (`oss.FCL.sf.mw.uiresources .../AknSkinContent/srcdata/
haze/`), the homescreen grid icon, and the `font_eon14_ascii` sheet from
SQUASHED.BDF in oss.FCL.sf.os.textandloc. The `x6_*` icons, wallpaper and
`s60ssb.ttf` come from `assets/ref_icons`, `assets/fonts/nokia/PROVENANCE.md`
and `../.scratch_x6wall`; verify with `python3
tools/r1_plasma_provenance_test.py` (read-only, exits 1 on FAIL). PLASMASHELL
itself is NOT Symbian code: port-authored, calling genuine WS32/FBSCLI/BITGDI
exports. It never creates RWindow/RWindowGroup/CWindowGc (CWindowGc faults
PD-KernelPF here); it draws into a CFbsBitmap with CFbsBitGc and flips via
CFbsScreenDevice — see the header of `genuine/desktop/build_plasmashell.py`.
