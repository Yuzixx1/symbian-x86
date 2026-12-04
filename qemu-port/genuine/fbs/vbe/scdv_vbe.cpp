// VBE-LFB adaptation of the GENUINE generic screen driver (SCDV.DLL).
//
// graphicsdeviceinterface/screendriver/{sbit,sgeneric} is compiled UNMODIFIED
// (see ../build_fbs.py).  On real hardware the driver asks HAL.DLL for its
// framebuffer through HAL::Get(HALData::EDisplay*); this port has no HAL.DLL,
// and its only pixel path is variant/qemu_display.cpp display_lfb(), published
// to user space through
//   UserSvr::ScreenInfo(TScreenInfoV01&)
//     -> Exec::HalFunction(EHalGroupDisplay, EDisplayHalScreenInfo)
//     -> variant/qemu_display.cpp DisplayHalFunction()
// which returns the live Bochs VBE LFB address plus the pixel size (and calls
// display_ensure_graphics() so the LFB is actually enabled before the first
// paint).  The display HAL attributes are therefore answered here from that
// bridge -- exactly how genuine/ewsrv/edisp_glue.cpp answers them for the
// kernel-side edisp driver.
//
// Documented deviations, all confined to this file:
//  * HAL::Set() and every non-display HAL attribute return KErrNotSupported
//    (no HAL.DLL in this port).
//  * The display mode presented is 32bpp colour.  DisplayMode16M() in the
//    genuine scnew.cpp returns EColor16MA (ARGB8888), so the driver creates a
//    CDrawThirtyTwoBppScreenBitmapAlpha over the LFB.  The VBE LFB ignores the
//    alpha byte, which is exactly what an EColor16MA screen surface expects
//    from the compositor, and the driver still does alpha blending in software.
//  * EDisplayMemoryHandle is refused on purpose: it makes
//    CScreenDeviceHelper::AddressFirstPixel() take the documented older path,
//    HAL::Get(EDisplayMemoryAddress) + HAL::Get(EDisplayOffsetToFirstPixel),
//    i.e. an absolute LFB pointer rather than an RChunk base -- the port has no
//    display chunk.
//  * Twips are derived at 96 dpi (1440 twips per inch), the same nominal
//    figure the port's EWSRV/edisp glue implies; only font-dpi scaling uses it.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>
#include <e32event_private.h>
#include <hal.h>

// --- the port's ScreenInfo bridge (variant/qemu_display.cpp) ----------------
// TScreenInfoV01 has a (zero-filling) constructor, so a plain file-scope
// instance would drag in a .init_array static initialiser -- and the port's DLL
// loader (variant/e32load.cpp E32LoadDll) calls no entry point, so it would
// never run.  The storage is therefore raw and zeroed by .bss, which is what
// that constructor does anyway; the build requires the image to have no
// .init_array at all.
static unsigned char sScreenInfoStorage[64]
    __attribute__((aligned(8)));
static TBool sScreenInfoFetched = EFalse;

static TScreenInfoV01& ScreenInfo()
    { return *(TScreenInfoV01*)sScreenInfoStorage; }

static void FetchScreenInfo()
    {
    if (sScreenInfoFetched)
        return;
    sScreenInfoFetched = ETrue;
    // Zero first: UserSvr::ScreenInfo returns void, so a missing display HAL
    // leaves iScreenAddressValid == 0 and the driver fails cleanly.
    for (TUint i = 0; i < sizeof(sScreenInfoStorage); ++i)
        ((TUint8*)sScreenInfoStorage)[i] = 0;
    TPckg<TScreenInfoV01> pckg(ScreenInfo());
    UserSvr::ScreenInfo(pckg);
    }

static TBool HaveScreen()
    {
    FetchScreenInfo();
    return ScreenInfo().iScreenAddressValid && ScreenInfo().iScreenSize.iWidth > 0
        && ScreenInfo().iScreenSize.iHeight > 0;
    }

static TInt Width()
    { return ScreenInfo().iScreenSize.iWidth; }

static TInt Height()
    { return ScreenInfo().iScreenSize.iHeight; }

static TInt BytesPerLine()
    { return Width() * 4; }              // VBE LFB is 32bpp, no padding

// --- display HAL attributes, answered from the VBE LFB ----------------------
TInt HAL::Get(HAL::TAttribute aAttribute, TInt& aValue)
    {
    switch (aAttribute)
        {
    case HALData::EDisplayNumModes:
        aValue = 1;                      // one mode: 32bpp colour
        return KErrNone;
    case HALData::EDisplayMode:
        aValue = 0;                      // the only mode
        return KErrNone;
    case HALData::EDisplayBitsPerPixel:
        // On input aValue carries the mode number; all modes are 32bpp.
        aValue = 32;
        return KErrNone;
    case HALData::EDisplayIsMono:
    case HALData::EDisplayIsPalettized:
        aValue = EFalse;
        return KErrNone;
    case HALData::EDisplayIsPixelOrderRGB:
        aValue = ETrue;
        return KErrNone;
    case HALData::EDisplayIsPixelOrderLandscape:
        aValue = ETrue;
        return KErrNone;
    case HALData::EDisplayXPixels:
        if (!HaveScreen())
            return KErrNotSupported;
        aValue = Width();
        return KErrNone;
    case HALData::EDisplayYPixels:
        if (!HaveScreen())
            return KErrNotSupported;
        aValue = Height();
        return KErrNone;
    case HALData::EDisplayMemoryAddress:
        if (!HaveScreen())
            return KErrNotSupported;
        aValue = (TInt)ScreenInfo().iScreenAddress;
        return KErrNone;
    case HALData::EDisplayOffsetToFirstPixel:
        aValue = 0;                      // no palette in front of the pixels
        return KErrNone;
    case HALData::EDisplayOffsetBetweenLines:
        if (!HaveScreen())
            return KErrNotSupported;
        aValue = BytesPerLine();
        return KErrNone;
    case HALData::EDisplayXTwips:
        if (!HaveScreen())
            return KErrNotSupported;
        aValue = Width() * 15;           // 1440 twips/inch at 96 dpi
        return KErrNone;
    case HALData::EDisplayYTwips:
        if (!HaveScreen())
            return KErrNotSupported;
        aValue = Height() * 15;
        return KErrNone;
    case HALData::EDisplayMemoryHandle:
        // Deliberately unsupported: see the header comment.
        return KErrNotSupported;
    default:
        return KErrNotSupported;
        }
    }

TInt HAL::Set(HAL::TAttribute /*aAttribute*/, TInt /*aValue*/)
    { return KErrNotSupported; }

TInt HAL::Get(TInt /*aDeviceNumber*/, HAL::TAttribute aAttribute, TInt& aValue)
    { return HAL::Get(aAttribute, aValue); }

TInt HAL::Set(TInt /*aDeviceNumber*/, HAL::TAttribute aAttribute, TInt aValue)
    { return HAL::Set(aAttribute, aValue); }

TUint CScreenDeviceHelper_VbeScreenWidth()
    { return HaveScreen() ? (TUint)Width() : 0u; }
