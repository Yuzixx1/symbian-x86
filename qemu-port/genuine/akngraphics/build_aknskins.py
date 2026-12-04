#!/usr/bin/env python3
"""build_aknskins.py -- build the GENUINE AKNSKINS.DLL as a PE2 E32 image.

Sources are the unmodified files named by
upstream-symbian/oss.FCL.sf.mw.uiresources/skins/AknSkins/group/AknSkins.mmp
(src/ + alsrc/ + rlsrc/) plus the genuine effect-plugin sources named by
AknSkinRenderLib.mmp (rlpluginsrc/ + rlpluginsrc/asm_versions/), compiled
through the proven genuine-source pipeline
(aplist/build_aplist.py engine, tools/genuine_build.py flags).
"""
import sys
import argparse
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent.parent      # qemu-port
sys.path.insert(0, str(PORT / "genuine" / "aplist"))

import build_aplist as base           # noqa: E402  (the shared engine)

HERE = PORT / "genuine" / "akngraphics"
REPO = PORT.parent
UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
SKINS = PORT.parent / "upstream-symbian" / "oss.FCL.sf.mw.uiresources" / \
    "skins" / "AknSkins"

SRC = [
    "src/AknsUtils.cpp",
    "src/AknsUtilsAppIcon.cpp",
    "src/AknsJavaUtils.cpp",
    "src/AknsDrawUtils.cpp",
    "src/AknsItemData.cpp",
    "src/AknsItemData2.cpp",
    "src/AknsAppSkinInstance.cpp",
    "src/AknsDataContext.cpp",
    "src/AknsContainerDataContext.cpp",
    "src/AknsControlContext.cpp",
    "src/AknsBackgroundLayout.cpp",
    "src/AknsBasicBackgroundControlContext.cpp",
    "src/AknsListBoxBackgroundControlContext.cpp",
    "src/AknsLayeredBackgroundControlContext.cpp",
    "src/AknsFrameBackgroundControlContext.cpp",
    "src/AknsCombinedBackgroundControlContext.cpp",
    "src/AknsMaskedLayerBackgroundControlContext.cpp",
    "src/AknsAppUiParameters.cpp",
    "src/AknsItemDataFactory.cpp",
    "src/AknsPointerStore.cpp",
    "src/AknsScalabilityUtils.cpp",
    "src/AknsRendererWrapper.cpp",
    "src/AknsFsHandleProvider.cpp",
    "alsrc/AknsAlAnimatorBmp.cpp",
    "alsrc/AknsAlEffectContext.cpp",
    "alsrc/AknsAlEffectParamContainer.cpp",
    "alsrc/AknsAlShared.cpp",
    "alsrc/AknsAlConversionUtil.cpp",
    "alsrc/AknsAlTimingModelRealTime.cpp",
    "alsrc/AknsAlTimingModelRelative.cpp",
    "alsrc/AknsAlAnimationValue.cpp",
    "alsrc/AknsEffectAnim.cpp",
    "rlsrc/AknSkinRenderLibDll.cpp",
    "rlsrc/AknsRlCommand.cpp",
    "rlsrc/AknsRlDefaultRenderer.cpp",
    "rlsrc/AknsRlEffectPlugin.cpp",
    "rlsrc/AknsRlInternalEffectPool.cpp",
    "rlsrc/AknsRlMasterLayout.cpp",
    "rlsrc/AknsRlUtils.cpp",
    # The genuine effect-plugin objects live in rlpluginsrc (named by
    # AknSkinRenderLib.mmp).  Folding rlsrc in without them left the 15
    # CAknsRlEffectPlugin*C1Ev constructors undefined, auto-stubbed to
    # zero-return, so every plugin object carried a NULL vtable and
    # CAknsRlInternalEffectPool::AddInstanceL faulted calling through it.
    "rlpluginsrc/AknsRlEffectPluginApplyColor.cpp",
    "rlpluginsrc/AknsRlEffectPluginApplyGfx.cpp",
    "rlpluginsrc/AknsRlEffectPluginAdjustChannels.cpp",
    "rlpluginsrc/AknsRlEffectPluginAlphaBlend.cpp",
    "rlpluginsrc/AknsRlEffectPluginBlackWhite.cpp",
    "rlpluginsrc/AknsRlEffectPluginBumpMap.cpp",
    "rlpluginsrc/AknsRlEffectPluginChannelBlend.cpp",
    "rlpluginsrc/AknsRlEffectPluginContrast.cpp",
    "rlpluginsrc/AknsRlEffectPluginConvolution.cpp",
    "rlpluginsrc/AknsRlEffectPluginGrayscale.cpp",
    "rlpluginsrc/AknsRlEffectPluginInvert.cpp",
    "rlpluginsrc/AknsRlEffectPluginMovingLayers.cpp",
    "rlpluginsrc/AknsRlEffectPluginNoise.cpp",
    "rlpluginsrc/AknsRlEffectPluginSaturation.cpp",
    "rlpluginsrc/AknsRlEffectPluginSolarize.cpp",
    "rlpluginsrc/AknsRlEffectUtil.cpp",
    "rlpluginsrc/AknsRlExpand.cpp",
    "rlpluginsrc/asm_versions/make_convo_bmp.cpp",
    "rlpluginsrc/asm_versions/convo_edge_64k.cpp",
    "rlpluginsrc/asm_versions/convo_blur_64k.cpp",
    "rlpluginsrc/asm_versions/convo_blur_gauss_64k.cpp",
    "rlpluginsrc/asm_versions/convo_emboss_soft_64k.cpp",
    "rlpluginsrc/asm_versions/convo_emboss_hard_64k.cpp",
    "rlpluginsrc/asm_versions/convo_enhance_detail_64k.cpp",
    "rlpluginsrc/asm_versions/convo_enhance_focus_64k.cpp",
    "rlpluginsrc/asm_versions/convo_soften_64k.cpp",
    "rlpluginsrc/asm_versions/convo_sharpen_64k.cpp",
    "rlpluginsrc/asm_versions/convo_sharpen_more_64k.cpp",
    "rlpluginsrc/asm_versions/asm_contrast.cpp",
]


def build(compile_only=False):
    base.OBJ = HERE / "obj"
    base.OUT = PORT / "genuine" / "build"
    base.IMPORTS = HERE / "imports"
    # The genuine CDL engine (genuine/akngraphics/cdl/build_cdlengine.py ->
    # genuine/build/CDLENGINE.DLL, genuine CdlEngineU.DEF positional exports)
    # becomes a resident provider, appended last so no symbol already bound to
    # an earlier provider changes its ordinal (the
    # genuine/avkon/build_avkon.py precedent).  This binds the genuine
    # CdlEngine::CustomisationInstance(TUid) -- CdlEngineU.def ordinal 67 --
    # where AKNSKINS's own sources call it, replacing the zero-return
    # imports/aknskins_stubs.S stub whose NULL instance the skin instance
    # dereferenced (the #PF cr2=0xf000e2c3 boot fault).  The genuine body
    # creates the real client engine on first call, exactly as every genuine
    # image binds CdlEngine.  Without the resident image the build fails here
    # rather than silently reverting to a faked import.
    cdlengine_dll = base.OUT / "CDLENGINE.DLL"
    if not compile_only and not cdlengine_dll.exists():
        raise SystemExit(
            "[aknskins] genuine/build/CDLENGINE.DLL is missing; run "
            "genuine/akngraphics/cdl/build_cdlengine.py first -- AKNSKINS "
            "must import CdlEngine::CustomisationInstance from the genuine "
            "engine, not a stub")
    base.PROVIDER_DEFS.append(
        ("cdlengine", UIRES / "layouts" / "cdl" / "CdlEngine" / "EABI" /
         "CdlEngineU.DEF"))
    mod = {
        "kind": "dll",
        "uid2": 0x1000008D,
        "uid3": 0x10005A26,
        "def": SKINS / "EABI" / "AKNSKINSU.DEF",
        "srcpath": SKINS,
        "sources": SRC,
        "incs": [HERE / "geninc",
                 PORT / "genuine" / "avkon" / "inc",
                 PORT / "genuine" / "eikctl" / "inc",
                 PORT / "genuine" / "eikctl" / "imports" / "inc",
                 UIRES / "uiresources_pub" / "skins_api" / "inc",
                 PORT / "genuine" / "uikon" / "inc",
                 PORT / "genuine" / "uikon" / "inc" / "uiklaf" / "private",
                 PORT / "genuine" / "uikon" / "inc" / "uiklaf" / "public",
                 SKINS / "polyinc", SKINS / "sdcinc",
                 PORT.parent / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
                 "genericservices" / "s60compatibilityheaders",
                 PORT.parent / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
                 "genericservices" / "s60compatibilityheaders" / "hwrm",
                 SKINS / "src", SKINS / "alsrc", SKINS / "rlsrc",
                 SKINS / "inc", SKINS / "srvinc", SKINS / "rlinc",
                 SKINS / "alinc", SKINS / "rlplugininc",
                 SKINS / "rlpluginsrc",
                 SKINS / "rlpluginsrc" / "asm_versions",
                 HERE / "geninc",
                 PORT / "genuine" / "avkon" / "inc"],
        "extra_flags": ["-frtti", "-fpermissive", "-Wno-narrowing"],
        # Port-owned copy in imports/: rlpluginsrc's DestroyPreservedIcon is
        # external-linkage in upstream and would collide with the identical
        # helper in src/AknsScalabilityUtils.cpp now that both DLLs' sources
        # share one image (see the copy's header comment).
        "src_overrides": {"AknsRlEffectPluginApplyGfx.cpp":
                          HERE / "imports" / "inc" /
                          "AknsRlEffectPluginApplyGfx.cpp"},
    }
    return base.build_module("aknskins", mod, compile_only=compile_only)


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
            raise SystemExit(f"[aknskins] e32read rejected {out}")
        print(f"[aknskins] e32read OK: {out}")


if __name__ == "__main__":
    main()
