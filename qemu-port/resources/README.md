# qemu-port/resources/ -- genuine S60 UI baseline resources

Real `.rsc`/`.rsg` pairs compiled by the GENUINE host RCOMP
(`qemu-port/host-tools/rcomp/build/rcomp`, Symbian rcomp 8.2 build 005 built
verbatim from `upstream-symbian/oss.FCL.interim.SFTools.LinuxBuild/
bintools/rcomp`) from unmodified upstream `.rss` sources.  Nothing here is a
reimplementation or stand-in; every output is reproducible from its upstream
source with `tools/r1_genuine_resources_test.py`.

## Baseline

| Output | Genuine source | Area |
| --- | --- | --- |
| `eikctl.rsc/.rsg` | `oss.FCL.sf.mw.classicui/uifw/eikctl/src/EIKCTL.RSS` (NAME ECTL) | UIKON control/editor resources: clocks, editor TBUFs (41 resources) |
| `caappscanner.rsc/.rsg` | `oss.FCL.sf.mw.homescreensrv/contentstorage/casrv/caappscanner/data/caappscanner.rss` (NAME CAS) | homescreen app-list scanner ECOM registration |
| `10281f13.rsc/.rsg` | `oss.FCL.sf.mw.uiresources/layouts/aknlayout2/generated/Nhd_akn_app/10281f13.rss` | AknLayout2 NHD layout/theme ECOM registration (the theme/layout data the S60 UI reads) |
| `2001b70b.rsc/.rsg` | `oss.FCL.sf.os.graphics/windowing/windowserver/nonnga/stdplugin/2001B70B.rss` | WSERV standard-plugin ECOM registration (std render-stage factory 0x2001B70A + flicker-buffer 0x2001B70C + fader 0x2001B70D; pairs with `sys/bin/2001B70B.DLL`, built by `genuine/stdplugin/build_stdplugin.py`) |

`manifest.json` holds size, SHA-256, the checked-UID header words and the
resource count of each output.

## How they were compiled

Genuine RCOMP has no include-path option, so the pipeline is the one the
Symbian build uses, with the host cpp in place of the Microsoft preprocessor:

```sh
cpp -I qemu-port/resources/include -I <component inc/...> SRC.rss -o SRC.i
qemu-port/host-tools/rcomp/build/rcomp -u -sSRC.i -oSRC.rsc -hSRC.rsg
```

The exact `-I` list per source is in `tools/r1_genuine_resources_test.py`
(`SOURCES`), which regenerates everything and validates the outputs.  The
canonical include roots used:

* `classicui/uifw/eikctl/src` (EIKCTL.RSS, eikclock.ra)
* `classicui/classicui_plat/ui_framework_definitions_api/inc`,
  `uiresources_pub/font_definition_api/inc`,
  `classicui_plat/avkon_localised_texts_api/loc`
* `homescreensrv/contentstorage/casrv/casrvmgr/inc`
* `uiresources/uiresources_plat/cdl_api/inc`
* `oss.FCL.sf.os.ossrv/lowlevellibsandfws/pluginfw/Framework/inc`

## Staged headers (`include/`)

The `.rss` files include headers that the real build flattens into
`epoc32/include` (`ecom/registryinfo.rh`) or ships under different letter case
(`<eikon.rh>` for `EIKON.RH`, `<cdlecom.hrh>` for `CdlEcom.hrh`).  Linux file
systems are case-sensitive; the Symbian build is not.  `include/` stages
symlinks to the genuine upstream files under the exact include names used.
The staging loop in the test resolves any further header by name from the
whole upstream tree, so no header content is ever copied or edited.

## RCOMP limitations hit

* **No include path**: rcomp resolves `#include` only relative to the `-i`
  base path, hence the cpp-first pipeline and the staged `include/` view.
* **Seekable input only**: rcomp probes a BOM and `fsetpos()`s back, so the
  preprocessed text must go through a regular file, not a pipe (a piped run
  prints `fsetpos error: Illegal seek` and produces nothing).
* **Argument syntax**: flags are concatenated (`-sSRC.i`, not `-s SRC.i`); a
  separate argument is silently ignored and rcomp then reads stdin.
* **Case-sensitive includes** as above.
* **Per-build generated headers**: sources needing `bldvariant.hrh` /
  `pathconfiguration.hrh` (e.g. `uiutils/Localizer/DirectoryLocalizer.rss`)
  cannot be compiled yet -- those headers are outputs of the Symbian build
  and do not exist anywhere in the upstream trees.  Bigger S60 resources
  (`avkon.rss`, `EIKSRVUI.RSS`, `Eikcdlg.rss`) additionally need a generated
  `avkon.rsg`, so compiling their bare upstream `.rss` without those generated
  headers is out of reach of a source-only baseline too.

  *2026-11-27*: the committed `avkon.rsc/.rsg`, `eiksrvui.rsc/.rsg` and
  `eikcdlg.rsc/.rsg` are genuine rcomp output from genuine builder sources
  (validated byte-identical by `tools/r1_genuine_resources2_test.py`) -- they
  are NOT fabricated; the "out of reach" note covers only compiling the bare
  upstream `.rss` without the generated `avkon.rsg`/build headers.

## Regenerate / validate

```sh
python3 qemu-port/tools/r1_genuine_resources_test.py
```
