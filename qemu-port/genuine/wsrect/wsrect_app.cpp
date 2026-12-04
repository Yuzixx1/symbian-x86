// wsrect_app.cpp -- WSRECT, the PHASE-26 WSERV de-risking probe.
//
// One question (qemu-port wave ph26): can the genuine window server paint?
// This image connects to the ALREADY-RUNNING genuine WSERV.E32 (started by
// the boot list, variant/e32load.cpp kGenuineBootList), creates a window
// through the resident genuine WS32.DLL, and draws ONE filled rectangle
// through a genuine CWindowGc -- the full client-marshal -> server-gc ->
// CWsScreenDevice -> CFbsScreenDevice/SCDV -> VBE LFB path.  No EikSrvs,
// no EikAppUiServer, no avkon, no FBS bitmap is involved: the UI chain is
// bypassed entirely and the only pixel producers are WSERV's own.
//
// Deterministic geometry (window coords are relative to the window origin
// at (64,64); the screen is 1024x768):
//     window        screen (64,64)-(320,224)   background fill: blue
//     rectangle     screen (96,96)-(288,192)   solid brush:     magenta
//     sample point  screen (192,144)          expected pixel:   (255,0,255)
//     background pt screen (80,70)            expected pixel:   (0,0,255)
//
// Two independent server-side paint ops, so a partial result is still a
// precise answer:
//   1. RWindow::SetBackgroundColor(blue) -- WSERV fills the window region
//      itself (no client draw commands at all).
//   2. CWindowGc::DrawRect(magenta) inside a BeginRedraw/EndRedraw pair --
//      the client-side gc marshals EWsGcOp draw commands to the server,
//      which executes them on its screen device.
//
// Every call is marker-logged with its return code (RDebug::Printf ->
// COM1).  After the draw the process parks forever on a never-completed
// request status (the same pattern genuine/wserv/wserv_glue.cpp uses), so
// the window stays on screen and the harness can screendump it.  Nothing
// is drawn after the "WSRECT: rect drawn" marker.
//
// Not genuine Symbian source: a genuine-API probe in the EIKSTART.CPP
// environment-construction shape (scheduler, RWsSession::Connect,
// CWsScreenDevice, root RWindowGroup, CWindowGc), the same sequence
// genuine/guifixture/guifixture_app.cpp performs.  Fail closed: any nonzero
// return aborts with a named panic (category "WSRECT") -- there are no
// simulated pixels anywhere in this image.

#include <e32std.h>
#include <e32base.h>
#include <e32debug.h>
#include <gdi.h>
#include <w32std.h>

// Port glue (the genuine/guifixture pattern): gcc emits the C++ sized global
// operator delete, which no genuine EABI def names.  Route it through the
// genuine EUSER heap API so every delete stays on the genuine heap.
void operator delete(void* aPtr) throw();
void operator delete(void* aPtr, unsigned int) throw();
void operator delete(void* aPtr) throw()              { User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int) throw() { User::Free(aPtr); }

// ---------------------------------------------------------------------------
// Deterministic probe constants.  tools/r1_wserv_rect_ph26_test.py mirrors
// these; keep the two in sync.
// ---------------------------------------------------------------------------

// Colours carry alpha 255: the screen device is EColor16MA (SCDV's 32bpp VBE
// adaptation) and a zero-alpha brush could blend to "no change".
static const TRgb KWindowBackground(0, 0, 255, 255);   // blue window fill
static const TRgb KRectColour(255, 0, 255, 255);       // magenta rectangle

// Absolute screen geometry (1024x768 screen).
static const TPoint KWindowPos(64, 64);
static const TSize KWindowSize(256, 160);              // -> (64,64)-(320,224)
static const TRect KRectScreen(TPoint(96, 96), TPoint(288, 192));

// Window-relative rectangle passed to CWindowGc::DrawRect (gc coordinates
// are relative to the window origin).
static const TPoint KRectOrigin(KRectScreen.iTl.iX - KWindowPos.iX,
                                KRectScreen.iTl.iY - KWindowPos.iY);
static const TPoint KRectBr(KRectScreen.iBr.iX - KWindowPos.iX,
                            KRectScreen.iBr.iY - KWindowPos.iY);

_LIT(KPanicCategory, "WSRECT");

static void ProbeL()
    {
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
    RDebug::Printf("WSRECT: screen %dx%d mode=%d",
                   size.iWidth, size.iHeight, (TInt)mode);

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
    User::LeaveIfError(win.SetExtentErr(KWindowPos, KWindowSize));  // WS32 87
    RDebug::Printf("WSRECT: SetExtentErr after r=0");

    // Paint op 1: WSERV's own background fill (no client draw commands).
    win.SetBackgroundColor(KWindowBackground);           // WS32 269
    RDebug::Printf("WSRECT: SetBackgroundColor(blue) sent");

    RDebug::Printf("WSRECT: Activate before");
    win.Activate();                                      // WS32 107
    RDebug::Printf("WSRECT: Activate after");

    // Paint op 2: the marshalled client draw.  BeginRedraw(rect) with no
    // pending redraw request is legal server-side (CWsRedrawMsgWindow::
    // BeginRedraw creates and promotes a pending-redraw segment,
    // nonnga/SERVER/redrawmsgwindow.cpp:430-452).
    RDebug::Printf("WSRECT: BeginRedraw before");
    win.BeginRedraw(TRect(KRectOrigin, KRectBr));        // WS32 265
    RDebug::Printf("WSRECT: BeginRedraw after");

    RDebug::Printf("WSRECT: gc.Activate before");
    gc->Activate(win);                                   // WS32 341
    RDebug::Printf("WSRECT: gc.Activate after");
    gc->SetPenStyle(CGraphicsContext::ENullPen);        // WS32 305
    gc->SetBrushStyle(CGraphicsContext::ESolidBrush);   // WS32 312
    gc->SetBrushColor(KRectColour);                     // WS32 311
    RDebug::Printf("WSRECT: brush=magenta pen=null, DrawRect before");
    gc->DrawRect(TRect(KRectOrigin, KRectBr));           // WS32 344
    RDebug::Printf("WSRECT: DrawRect after (no leave)");
    gc->Deactivate();                                    // WS32 292
    RDebug::Printf("WSRECT: gc.Deactivate after");

    RDebug::Printf("WSRECT: EndRedraw before");
    win.EndRedraw();                                     // WS32 276
    RDebug::Printf("WSRECT: EndRedraw after");

    RDebug::Printf("WSRECT: Flush before");
    ws.Flush();                                          // WS32 69
    RDebug::Printf("WSRECT: rect drawn win=(64,64)-(320,224) "
                   "rect=(96,96)-(288,192) magenta brush");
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
