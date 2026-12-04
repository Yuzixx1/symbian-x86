// wsrect_app.cpp -- WSRECT, the PHASE-26/31 WSERV de-risking probe.
//
// PHASE-26 (proven, boot ph30a, harness 10/0): the genuine window server
// paints.  RWsSession -> CWsScreenDevice -> RWindowGroup ->
// CWsScreenDevice::CreateContext -> RWindow -> SetBackgroundColor(blue) ->
// BeginRedraw -> CWindowGc DrawRect(magenta) -> EndRedraw: the first
// client-drawn pixels this project ever produced.
//
// PHASE-31 (this wave): through the SAME genuine path, two more real
// elements, every link of which is genuine code:
//   1. A REAL S60 ICON.  CFbsBitmap::Load of
//      C:\resource\apps\avkonleg.mbm -- the genuine committed AVKON bitmap
//      file upstream AvKon/srcdata/AVKON_LEGACY.MBM (staged under the 8.3
//      FAT name the port's file server presents) -- bitmap index 411
//      (44x44 EColor256, a blue padlock) and its mask index 412 (44x44
//      EGray2, white = drawn).  Drawn twice: plain
//      CWindowGc::DrawBitmap(TPoint,CFbsBitmap*) (icon A: the colour
//      bitmap's own black background is drawn too), and
//      CWindowGc::DrawBitmapMasked (icon B: the window background shows
//      through where the mask is black).  No AknIconUtils, no scaling: the
//      bitmap's own 44x44 size is used.
//   2. REAL TEXT in the REAL "Series 60 Sans" face.
//      CWsScreenDevice::GetNearestFontInTwips(TFontSpec("Series 60
//      Sans", 360 twips)) -> the genuine font store (FBSERV + FNTSTR +
//      FreeType over the staged C:\resource\fonts\S60SNR.TTF) answers a
//      genuine CFbsFont; CWindowGc::UseFont(font) + DrawText("Series 60")
//      rasterises real glyphs through genuine FreeType.  No fabricated
//      font, no drawn placeholder.
//
// Deterministic geometry (screen 1024x768; all drawing coordinates are
// window-relative, the window origin is (64,64), window 320x160 ->
// screen (64,64)-(384,224):
//     magenta rect   win (32,32)-(224,128)   screen (96,96)-(288,192)
//     icon A         win (226,16) 44x44      screen (290,80)-(334,124)
//     icon B         win (274,16) 44x44      screen (338,80)-(382,124)
//     text baseline  win (16,152)            screen (80,216)
//     sample points  screen (192,144) rect centre     = (255,0,255)
//                    screen (80,70) window background = (0,0,255)
//                    screen (308,106) icon A interior (source pixel (18,26),
//                             a dark-blue padlock pixel)
//                    screen (292,82)  icon A corner   = (0,0,0) black
//                    screen (356,106) icon B interior  = same colour as A
//                    screen (340,82)  icon B corner    = (0,0,255) BLUE (masked out)
//                    screen (76+...,210) text ink row (white pen)
//
// Fail closed: every call is marker-logged with its return code; the bitmap
// size/display-mode and the font request result are CHECKED, and any failure
// aborts with a named panic (category "WSRECT") -- no placeholder element
// is ever drawn instead.  After the draw the process parks forever on a
// never-completed request status (the same pattern
// genuine/wserv/wserv_glue.cpp uses), so the window stays on screen and the
// harness can screendump it.
//
// Not genuine Symbian source: a genuine-API probe in the EIKSTART.CPP
// environment-construction shape (scheduler, RWsSession::Connect,
// CWsScreenDevice, root RWindowGroup, CWindowGc).  [ph27] file-scope statics
// are live-checked because .init_array runs (user/start.S walks it before
// app_main); zero statics name that mechanism as broken and abort.

#include <e32std.h>
#include <e32base.h>
#include <e32debug.h>
#include <gdi.h>
#include <fbs.h>
#include <w32std.h>

// Port glue (the genuine/guifixture pattern): gcc emits the C++ sized global
// operator delete, which no genuine EABI def names.  Route it through the
// genuine EUSER heap API so every delete stays on the genuine heap.
void operator delete(void* aPtr) throw();
void operator delete(void* aPtr, unsigned int) throw();
void operator delete(void* aPtr) throw()              { User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int) throw() { User::Free(aPtr); }

// ---------------------------------------------------------------------------
// Deterministic probe geometry.  tools/r1_wserv_rect_ph26_test.py (ph26 rows)
// and tools/r1_wserv_icon_ph31_test.py (ph31 rows) mirror these; keep them
// in sync.  Colours carry alpha 255: the screen device is EColor16MA (the
// 32bpp VBE adaptation) and a zero-alpha brush could blend to "no change".
// ---------------------------------------------------------------------------

static const TRgb windowBackground(0, 0, 255, 255);   // blue window fill
static const TRgb rectColour(255, 0, 255, 255);       // magenta rectangle
static const TRgb textColour(255, 255, 255, 255);     // white text pen
static const TPoint windowPos(64, 64);
static const TSize windowSize(320, 160);               // -> (64,64)-(384,224)
static const TRect rectScreen(TPoint(96, 96), TPoint(288, 192));
// rectWin / icon positions are derived from the statics at runtime (stack),
// so the probe draws exactly where the file-scope statics say.

// The genuine AVKON icon: C:\resource\apps\avkonleg.mbm is the staged copy of
// upstream AvKon/srcdata/AVKON_LEGACY.MBM; index 411 = 44x44 EColor256 blue
// padlock, index 412 = 44x44 EGray2 mask (white = drawn).
_LIT(KIconFile, "C:\\resource\\apps\\avkonleg.mbm");
const TInt KIconIndex = 411;
const TInt KMaskIndex = 412;
const TInt KIconWidth = 44;
const TInt KIconHeight = 44;

// The genuine S60 font face and request height (twips; the SCDV adaptation
// assumes 96 dpi, 15 twips per pixel -> 360 twips = 24 px design height).
_LIT(KFontName, "Series 60 Sans");
const TInt KFontHeightTwips = 360;
_LIT(KTextDrawn, "Series 60");

// Icon screen geometry (window-relative derived at runtime).
static const TPoint iconAPosScreen(290, 80);           // plain DrawBitmap
static const TPoint iconBPosScreen(338, 80);           // DrawBitmapMasked
static const TPoint textBaselineScreen(80, 216);      // DrawText baseline

// [ph26b] Readback limits (plain ints: real .data initialisers).
const TInt KReadbackPixels = 8;                  // pixels per readback
const TInt KReadbackBytes = KReadbackPixels * 4; // EColor16MA = 4 B/px
const TInt KMaxRedrawEvents = 6;

_LIT(KPanicCategory, "WSRECT");

// One-pixel-row readback through the genuine CWsScreenDevice -> WSERV ->
// SCDV -> LFB path (defined after ProbeL; forward-declared here).
static void Readback(CWsScreenDevice* aScreen, const TPoint& aPos,
                     const char* aLabel, TInt aRound);
static void MemFill(TAny* aPtr, TInt aSize);

// The full deterministic element set: magenta rect + icon A (plain
// DrawBitmap) + icon B (DrawBitmapMasked) + text (UseFont/DrawText).
// Used for BOTH the initial redraw and every redraw-event response, so a
// replayed segment can never regress to a rect-only window.
static void DrawAllElements(CWindowGc* aGc, CFont* aFont,
                            CFbsBitmap* aIcon, CFbsBitmap* aMask,
                            const TRect& aRectWin)
    {
    // 1. the ph26 magenta rectangle (solid brush, no pen)
    aGc->SetPenStyle(CGraphicsContext::ENullPen);        // WS32 305
    aGc->SetBrushStyle(CGraphicsContext::ESolidBrush);   // WS32 312
    aGc->SetBrushColor(rectColour);                      // WS32 311
    aGc->DrawRect(aRectWin);                             // WS32 344

    // 2. icon A: DrawBitmap with an EXPLICIT dest rect (WS32 294,
    //    EWsGcOpDrawBitmap3).  The TPoint overload is a TWIPS-SCALING API:
    //    genuine CFbsBitGc::DrawBitmap(aPos,aSource) sizes the dest from
    //    the bitmap header's SizeInTwips (bitgdi DRAWBMP.CPP:43), and this
    //    MBM's header declares 44x44 px as 66x66 twips, which measures
    //    4x4 px on the 96dpi SCDV screen (boot ph31a: a 4x4 miniature
    //    padlock).  With dest == srcRect (0,0,44,44) this overload blits
    //    1:1 with no twips and no scaling (the same no-twips path
    //    DrawBitmapMasked proved pixel-perfect in ph31a).
    aGc->DrawBitmap(TRect(TPoint(iconAPosScreen.iX - windowPos.iX,
                                 iconAPosScreen.iY - windowPos.iY),
                          TSize(KIconWidth, KIconHeight)),
                    aIcon,
                    TRect(0, 0, KIconWidth, KIconHeight)); // WS32 294

    // 3. icon B: DrawBitmapMasked with the genuine EGray2 mask,
    //    invertMask = EFalse (mask black = not drawn: the blue window
    //    background must show through around the padlock).
    aGc->DrawBitmapMasked(TRect(TPoint(iconBPosScreen.iX - windowPos.iX,
                                       iconBPosScreen.iY - windowPos.iY),
                                TSize(KIconWidth, KIconHeight)),
                          aIcon,
                          TRect(0, 0, KIconWidth, KIconHeight),
                          aMask,
                          EFalse);                      // WS32 467

    // 4. real text in the real Series 60 Sans face: white solid pen.
    aGc->UseFont(aFont);                                 // WS32 340
    aGc->SetPenStyle(CGraphicsContext::ESolidPen);
    aGc->SetBrushStyle(CGraphicsContext::ENullBrush);
    aGc->SetPenColor(textColour);                        // WS32 306
    aGc->DrawText(KTextDrawn,
                  TPoint(textBaselineScreen.iX - windowPos.iX,
                          textBaselineScreen.iY - windowPos.iY)); // WS32 346
    }

static void ProbeL()
    {
    // Derived at runtime from the file-scope statics (see the [ph27] note):
    // if .init_array did not run, the statics are zero and the live-check
    // below names it instead of drawing a zero-size window.
    const TRect rectWin(TPoint(rectScreen.iTl.iX - windowPos.iX,
                               rectScreen.iTl.iY - windowPos.iY),
                        TPoint(rectScreen.iBr.iX - windowPos.iX,
                               rectScreen.iBr.iY - windowPos.iY));
    const TRect redrawWin(TPoint(0, 0),
                          TPoint(windowSize.iWidth, windowSize.iHeight));
    RDebug::Printf("WSRECT: geometry live-check (statics: real values mean "
                   ".init_array ran in this image) window=(%d,%d) %dx%d "
                   "rect=(%d,%d)-(%d,%d) brush=%08x bg=%08x",
                   windowPos.iX, windowPos.iY, windowSize.iWidth,
                   windowSize.iHeight,
                   rectScreen.iTl.iX, rectScreen.iTl.iY,
                   rectScreen.iBr.iX, rectScreen.iBr.iY,
                   rectColour.Internal(), windowBackground.Internal());
    if (windowSize.iWidth <= 0 || windowSize.iHeight <= 0 ||
        rectScreen.IsEmpty() || rectColour.Internal() == 0 ||
        windowBackground.Internal() == 0)
        {
        RDebug::Printf("WSRECT: STATIC-INIT FAIL: file-scope statics are "
                       "zero -- .init_array did not run; not drawing");
        return;
        }

    RWsSession ws;                                       // WS32 ctor inline
    RDebug::Printf("WSRECT: ws.Connect before");
    User::LeaveIfError(ws.Connect());                    // WS32 70
    RDebug::Printf("WSRECT: ws.Connect after r=0");

    CWsScreenDevice* screen = new (ELeave) CWsScreenDevice(ws);  // WS32 185
    RDebug::Printf("WSRECT: screen allocated, Construct before");
    User::LeaveIfError(screen->Construct());             // WS32 184
    RDebug::Printf("WSRECT: screen.Construct after r=0");

    const TSize size = screen->SizeInPixels();           // WS32 397
    const TDisplayMode mode = screen->DisplayMode();    // WS32 82/392
    const TSize twips = screen->SizeInTwips();
    RDebug::Printf("WSRECT: screen %dx%d mode=%d twips=%dx%d",
                   size.iWidth, size.iHeight, (TInt)mode,
                   twips.iWidth, twips.iHeight);

    RWindowGroup group(ws);                              // WS32 158
    RDebug::Printf("WSRECT: group.Construct before");
    User::LeaveIfError(group.Construct((TUint32)0x52524354));  // "RRCT"
    RDebug::Printf("WSRECT: group.Construct after r=0");

    // The window gc MUST come from CWsScreenDevice::CreateContext (WS32 176):
    // that performs the full two-phase construction including the SERVER-side
    // CWsGc.  A bare `new CWindowGc` builds only the client half and WSERV
    // died in CWsGc::Activate (measured, genuine/guifixture [FIXDIAG] note).
    CWindowGc* gc = NULL;
    RDebug::Printf("WSRECT: CreateContext before");
    User::LeaveIfError(screen->CreateContext((CGraphicsContext*&)gc));
    RDebug::Printf("WSRECT: CreateContext after r=0 gc=%08x",
                   (TUint)(TLinAddr)gc);

    RWindow win(ws);                                     // WS32 278
    RDebug::Printf("WSRECT: win.Construct before");
    User::LeaveIfError(win.Construct(group, (TUint32)0x52524354));  // WS32 275
    RDebug::Printf("WSRECT: win.Construct after r=0");

    RDebug::Printf("WSRECT: SetExtentErr before");
    User::LeaveIfError(win.SetExtentErr(windowPos, windowSize));  // WS32 87
    RDebug::Printf("WSRECT: SetExtentErr after r=0");

    // Paint op 1: WSERV's own background fill (no client draw commands).
    win.SetBackgroundColor(windowBackground);           // WS32 269
    RDebug::Printf("WSRECT: SetBackgroundColor(blue) sent");

    RDebug::Printf("WSRECT: Activate before");
    win.Activate();                                      // WS32 107
    RDebug::Printf("WSRECT: Activate after");

    // ------------------------------------------------------------------
    // [ph31] ELEMENT 1: the genuine S60 icon, loaded from the staged
    // genuine AVKON MBM through the genuine FBSERV bitmap-file path
    // (CFbsBitmap::Load -> fbserv TBitmapFileAdmin -> byteRLE decompression
    // in genuine bitgdi).  Fail closed: handle, size and display mode are
    // all checked; a failed load aborts the probe with a named panic, it
    // never draws a placeholder.
    // ------------------------------------------------------------------
    CFbsBitmap* icon = new (ELeave) CFbsBitmap();       // FBSCLI 31
    RDebug::Printf("WSRECT: icon Load before file=%S idx=%d",
                   &KIconFile, KIconIndex);
    User::LeaveIfError(icon->Load(KIconFile, KIconIndex, ETrue));  // FBSCLI 22
    const TSize iconSize = icon->SizeInPixels();         // FBSCLI 117
    const TDisplayMode iconMode = icon->DisplayMode();   // FBSCLI 109
    RDebug::Printf("WSRECT: icon Load after r=0 handle=%08x %dx%d mode=%d",
                   (TUint)icon->Handle(), iconSize.iWidth, iconSize.iHeight,
                   (TInt)iconMode);
    if (icon->Handle() == 0 ||
        iconSize.iWidth != KIconWidth || iconSize.iHeight != KIconHeight ||
        iconMode != EColor256)
        {
        RDebug::Printf("WSRECT: ICON LOAD BAD: handle=%08x size=%dx%d "
                       "mode=%d (expected 44x44 EColor256)",
                       (TUint)icon->Handle(), iconSize.iWidth,
                       iconSize.iHeight, (TInt)iconMode);
        User::Leave(KErrCorrupt);
        }

    CFbsBitmap* mask = new (ELeave) CFbsBitmap();
    RDebug::Printf("WSRECT: mask Load before idx=%d", KMaskIndex);
    User::LeaveIfError(mask->Load(KIconFile, KMaskIndex, ETrue));
    const TSize maskSize = mask->SizeInPixels();
    const TDisplayMode maskMode = mask->DisplayMode();
    RDebug::Printf("WSRECT: mask Load after r=0 handle=%08x %dx%d mode=%d",
                   (TUint)mask->Handle(), maskSize.iWidth, maskSize.iHeight,
                   (TInt)maskMode);
    if (mask->Handle() == 0 ||
        maskSize.iWidth != KIconWidth || maskSize.iHeight != KIconHeight ||
        maskMode != EGray2)
        {
        RDebug::Printf("WSRECT: MASK LOAD BAD: handle=%08x size=%dx%d "
                       "mode=%d (expected 44x44 EGray2)",
                       (TUint)mask->Handle(), maskSize.iWidth,
                       maskSize.iHeight, (TInt)maskMode);
        User::Leave(KErrCorrupt);
        }

    // ------------------------------------------------------------------
    // [ph31] ELEMENT 2: the genuine "Series 60 Sans" face, through the
    // client typeface store -> WSERV -> FBSERV font store -> FNTSTR ->
    // FreeType over the staged S60SNR.TTF.  Fail closed on any error: no
    // fabricated font is ever used.
    // ------------------------------------------------------------------
    CFont* font = NULL;
    TFontSpec fontSpec(KFontName, KFontHeightTwips);
    RDebug::Printf("WSRECT: GetNearestFontInTwips before name=%S h=%d",
                   &KFontName, KFontHeightTwips);
    const TInt fontErr = screen->GetNearestFontInTwips(font, fontSpec); // 179
    if (fontErr != KErrNone || font == NULL)
        {
        RDebug::Printf("WSRECT: FONT FAIL: GetNearestFontInTwips r=%d "
                       "font=%08x (no fallback, aborting)",
                       fontErr, (TUint)(TLinAddr)font);
        User::Leave(fontErr != KErrNone ? fontErr : KErrNotReady);
        }
    RDebug::Printf("WSRECT: GetNearestFontInTwips after r=0 font=%08x "
                   "height=%d ascent=%d descent=%d width(%S)=%d",
                   (TUint)(TLinAddr)font,
                   font->HeightInPixels(), font->AscentInPixels(),
                   font->DescentInPixels(), &KTextDrawn,
                   font->TextWidthInPixels(KTextDrawn));

    // ------------------------------------------------------------------
    // The initial client draw: ONE redraw segment over the whole window
    // carrying all four elements.  Store/replay (the ph30-proven path)
    // serialises every op; the compositor replays them on its gc.
    // ------------------------------------------------------------------
    RDebug::Printf("WSRECT: BeginRedraw before");
    win.BeginRedraw(redrawWin);                          // WS32 265
    RDebug::Printf("WSRECT: BeginRedraw after");

    RDebug::Printf("WSRECT: gc.Activate before");
    gc->Activate(win);                                   // WS32 341
    RDebug::Printf("WSRECT: gc.Activate after");
    DrawAllElements(gc, font, icon, mask, rectWin);
    gc->Deactivate();                                    // WS32 292
    RDebug::Printf("WSRECT: gc.Deactivate after");

    RDebug::Printf("WSRECT: EndRedraw before");
    win.EndRedraw();                                     // WS32 276
    RDebug::Printf("WSRECT: EndRedraw after");

    RDebug::Printf("WSRECT: Flush before");
    ws.Flush();                                          // WS32 69
    RDebug::Printf("WSRECT: rect drawn win=(%d,%d)-(%d,%d) "
                   "rect=(%d,%d)-(%d,%d) magenta brush",
                   windowPos.iX, windowPos.iY,
                   windowPos.iX + windowSize.iWidth,
                   windowPos.iY + windowSize.iHeight,
                   rectScreen.iTl.iX, rectScreen.iTl.iY,
                   rectScreen.iBr.iX, rectScreen.iBr.iY);
    RDebug::Printf("WSRECT: all elements drawn: iconA=(%d,%d) DrawBitmap "
                   "explicit-rect 1:1, iconB=(%d,%d) DrawBitmapMasked "
                   "idx=%d/%d, text=\"%S\" baseline=(%d,%d) font \"%S\" "
                   "%d twips",
                   iconAPosScreen.iX, iconAPosScreen.iY,
                   iconBPosScreen.iX, iconBPosScreen.iY,
                   KIconIndex, KMaskIndex,
                   &KTextDrawn, textBaselineScreen.iX, textBaselineScreen.iY,
                   &KFontName, KFontHeightTwips);

    // -----------------------------------------------------------------
    // [ph26b] Server-side readback: CWsScreenDevice::GetScanLine (WS32
    // 393) asks WSERV (and through it SCDV/the LFB) what the pixel
    // actually is -- independent of the visible scanout.
    // -----------------------------------------------------------------
    Readback(screen, TPoint(192, 144), "rect-centre", 0);
    Readback(screen, TPoint(80, 70), "window-bg", 0);
    Readback(screen, TPoint(308, 106), "iconA-interior", 0);
    Readback(screen, TPoint(292, 82), "iconA-corner", 0);
    Readback(screen, TPoint(356, 106), "iconB-interior", 0);
    Readback(screen, TPoint(340, 82), "iconB-maskedout", 0);
    Readback(screen, TPoint(76, 210), "text-row-x76", 0);
    Readback(screen, TPoint(84, 210), "text-row-x84", 0);

    // -----------------------------------------------------------------
    // [ph26b] The genuine client redraw contract: RedrawReady + GetRedraw
    // + a response, what a real client does.  Every response redraws ALL
    // elements (a replayed segment must never regress to rect-only).
    // -----------------------------------------------------------------
    for (TInt i = 0; i < KMaxRedrawEvents; ++i)
        {
        TRequestStatus ready;
        RDebug::Printf("WSRECT: RedrawReady before (%d/%d)",
                       i + 1, KMaxRedrawEvents);
        ws.RedrawReady(&ready);                          // WS32 7
        User::WaitForRequest(ready);                      // EUSER 604
        TWsRedrawEvent redrawEvent;
        MemFill(&redrawEvent, sizeof(redrawEvent));
        ws.GetRedraw(redrawEvent);                       // WS32 73
        const TRect rect = redrawEvent.Rect();
        RDebug::Printf("WSRECT: redraw event %d handle=%08x "
                       "rect=(%d,%d,%d,%d)",
                       i + 1, (TUint)redrawEvent.Handle(),
                       rect.iTl.iX, rect.iTl.iY, rect.iBr.iX, rect.iBr.iY);

        RDebug::Printf("WSRECT: response BeginRedraw before");
        win.BeginRedraw(rect);                           // WS32 265
        RDebug::Printf("WSRECT: response BeginRedraw after");
        gc->Activate(win);                                // WS32 341
        DrawAllElements(gc, font, icon, mask, rectWin);
        gc->Deactivate();                                 // WS32 292
        win.EndRedraw();                                  // WS32 276
        ws.Flush();                                       // WS32 69
        RDebug::Printf("WSRECT: redraw event %d served", i + 1);
        Readback(screen, TPoint(192, 144), "rect-centre", i + 1);
        Readback(screen, TPoint(356, 106), "iconB-interior", i + 1);
        }
    RDebug::Printf("WSRECT: event loop done (%d events served)",
                   KMaxRedrawEvents);
    }

// One-pixel (or aLength-pixel) scanline readback through the genuine
// CWsScreenDevice -> WSERV -> SCDV -> LFB path.  Prints the raw bytes so
// the serial log carries the measured value itself.
static void MemFill(TAny* aPtr, TInt aSize)
    {
    TUint8* p = reinterpret_cast<TUint8*>(aPtr);
    for (TInt i = 0; i < aSize; ++i)
        p[i] = 0;
    }

static void Readback(CWsScreenDevice* aScreen, const TPoint& aPos,
                     const char* aLabel, TInt aRound)
    {
    TBuf8<KReadbackBytes> buf;
    buf.SetMax();                       // the descriptor length is the ask
    aScreen->GetScanLine(buf, aPos, KReadbackPixels, EColor16MA);  // WS32 393
    RDebug::Printf("WSRECT: readback[%s] round=%d at(%d,%d) len=%d "
                   "bytes=%02x%02x%02x%02x %02x%02x%02x%02x",
                   aLabel, aRound, aPos.iX, aPos.iY, buf.Length(),
                   buf.Length() > 0 ? buf[0] : 0,
                   buf.Length() > 1 ? buf[1] : 0,
                   buf.Length() > 2 ? buf[2] : 0,
                   buf.Length() > 3 ? buf[3] : 0,
                   buf.Length() > 4 ? buf[4] : 0,
                   buf.Length() > 5 ? buf[5] : 0,
                   buf.Length() > 6 ? buf[6] : 0,
                   buf.Length() > 7 ? buf[7] : 0);
    }

extern "C" TInt E32Main();

extern "C" int app_main(void)
    {
    return E32Main();
    }

GLDEF_C TInt E32Main()
    {
    RDebug::Printf("WSRECT: E32Main entered");
    CTrapCleanup* cleanup = CTrapCleanup::New();
    if (!cleanup)
        {
        RDebug::Printf("WSRECT: CTrapCleanup::New failed");
        return KErrNoMemory;
        }

    TInt err = KErrNone;
    TRAP(err,
        {
        // The environment construction of EIKSTART.CPP:38-127 / CCoeEnv:
        // scheduler, then the WS32 session/screen/group/gc work in ProbeL.
        CActiveScheduler* scheduler = new (ELeave) CActiveScheduler;
        CActiveScheduler::Install(scheduler);
        ProbeL();
        });
    RDebug::Printf("WSRECT: environment leave r=%d", err);
    if (err != KErrNone)
        User::Panic(KPanicCategory, err);

    // Park forever on a request status nothing completes: the window stays
    // up and owns its pixels; the harness screendumps then kills QEMU.
    // (Same pattern as genuine/wserv/wserv_glue.cpp's duplicate-instance
    // block; spurious completions just re-park.)
    TRequestStatus parked;          // KRequestPending
    RDebug::Printf("WSRECT: parked, window stays up");
    for (;;)
        User::WaitForRequest(parked);                    // EUSER 604
    // NOT REACHED
    }
