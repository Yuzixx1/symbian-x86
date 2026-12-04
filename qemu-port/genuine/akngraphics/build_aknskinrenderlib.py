#!/usr/bin/env python3
"""build_aknskinrenderlib.py -- build the GENUINE AKNSKINRENDERLIB.DLL (PE2 E32).

Sources are the unmodified files named by
upstream-symbian/oss.FCL.sf.mw.uiresources/skins/AknSkins/group/AknSkinRenderLib.mmp
(rlsrc/ + rlpluginsrc/), compiled through the proven genuine-source pipeline
(aplist/build_aplist.py engine, tools/genuine_build.py flags).
"""
import sys
import argparse
from pathlib import Path


PORT = Path(__file__).resolve().parent.parent.parent
HERE = PORT / "genuine" / "akngraphics"
sys.path.insert(0, str(PORT / "genuine" / "aplist"))

import build_aplist as base           # noqa: E402  (the shared engine)

SKINS = (PORT.parent / "upstream-symbian" / "oss.FCL.sf.mw.uiresources" /
         "skins" / "AknSkins")

SRC = [
    "rlsrc/AknSkinRenderLibDll.cpp",
    "rlsrc/AknsRlCommand.cpp",
    "rlsrc/AknsRlDefaultRenderer.cpp",
    "rlsrc/AknsRlEffectPlugin.cpp",
    "rlsrc/AknsRlInternalEffectPool.cpp",
    "rlsrc/AknsRlMasterLayout.cpp",
    "rlsrc/AknsRlUtils.cpp",
    "rlpluginsrc/AknsRlEffectPluginApplyColor.cpp",
    "rlpluginsrc/AknsRlEffectPluginApplyGfx.cpp",
    "rlpluginsrc/AknsRlEffectPluginAdjustChannels.cpp",
    "rlpluginsrc/AknsRlEffectPluginAlphaBlend.cpp",
    "rlpluginsrc/AknsRlEffectPluginBlackWhite.cpp",
    "rlpluginsrc/AknsRlEffectPluginContrast.cpp",
    "rlpluginsrc/AknsRlEffectPluginConvolution.cpp",
    "rlpluginsrc/AknsRlEffectPluginGrayscale.cpp",
    "rlpluginsrc/AknsRlEffectPluginInvert.cpp",
    "rlpluginsrc/AknsRlEffectPluginMovingLayers.cpp",
    "rlpluginsrc/AknsRlEffectPluginNoise.cpp",
    "rlpluginsrc/AknsRlEffectPluginSaturation.cpp",
    "rlpluginsrc/AknsRlEffectUtil.cpp",
    "rlpluginsrc/AknsRlExpand.cpp",
    "rlpluginsrc/asm_versions/make_convo_bmp.cpp",
    "rlpluginsrc/asm_versions/convo_edge_64k.cpp",
    "rlpluginsrc/asm_versions/convo_blur_gauss_64k.cpp",
    "rlpluginsrc/asm_versions/convo_emboss_soft_64k.cpp",
    "rlpluginsrc/asm_versions/convo_emboss_hard_64k.cpp",
    "rlpluginsrc/asm_versions/convo_enhance_detail_64k.cpp",
    "rlpluginsrc/asm_versions/convo_enhance_focus_64k.cpp",
    "rlpluginsrc/asm_versions/convo_sharpen_64k.cpp",
    "rlpluginsrc/asm_versions/convo_sharpen_more_64k.cpp",
    "rlpluginsrc/asm_versions/asm_contrast.cpp",
    "alsrc/AknsAlAnimationFactory.cpp",
    "alsrc/AknsAlAnimationValue.cpp",
    "alsrc/AknsAlTimingModelRealTime.cpp",
    "alsrc/AknsAlTimingModelRelative.cpp",
    "polysrc/AknsAlPolyBase.cpp",
    "polysrc/AknsAlPolyLine.cpp",
    "polysrc/AknsAlPolyLine1D.cpp",
    "src/AknsFsHandleProvider.cpp",
]


def build(compile_only=False):
    base.OBJ = HERE / "obj"
    base.OUT = PORT / "genuine" / "build"
    base.IMPORTS = HERE / "imports"
    mod = {
        "kind": "dll",
        "uid2": 0x1000008D,
        "uid3": 0x101F8739,
        "def": SKINS / "EABI" / "AknSkinRenderLibU.DEF",
        "srcpath": SKINS,
        "sources": SRC,
        "incs": [PORT / "genuine" / "avkon" / "inc",
                 HERE / "geninc",
                 SKINS / "rlsrc", SKINS / "rlpluginsrc",
                 SKINS / "inc", SKINS / "rlinc", SKINS / "srvinc",
                 SKINS / "alinc", SKINS / "polyinc", SKINS / "rlplugininc",
                 SKINS / "rlpluginsrc" / "asm_versions",
                 PORT / "genuine" / "eikctl" / "inc",
                 PORT / "genuine" / "avkon" / "inc"],
        "extra_flags": ["-frtti", "-fpermissive", "-Wno-narrowing"],
    }
    return base.build_module("aknskinrenderlib", mod,
                             compile_only=compile_only)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()
    out = build(compile_only=args.compile_only)
    if out:
        r = base.run(sys.executable, PORT / "tools" / "e32read.py", out,
                     "--quiet")
        if r.returncode:
            raise SystemExit(f"[aknskinrenderlib] e32read rejected {out}")
        print(f"[aknskinrenderlib] e32read OK: {out}")


if __name__ == "__main__":
    main()
