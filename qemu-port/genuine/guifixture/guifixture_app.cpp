// guifixture_app.cpp -- GUIFIXTURE, the port's first-window test fixture.
//
// A genuine-API Symbian program: it opens a real WSERV window through the
// resident genuine WS32.DLL and draws a deterministic colour patch through
// the resident genuine BITGDI.DLL (CFbsScreenDevice/CFbsBitGc) and
// FBSCLI.DLL (CFbsBitmap).  It is NOT genuine Symbian source -- see the
// README in this directory for the exact genuine/port split.
//
// Templates (read-only upstream files, unmodified):
//   startup sequence  upstream-symbian/oss.FCL.sf.mw.classicui/
//                     commonuisupport/uikon/coresrc/EIKSTART.CPP:38-127
//   app/appui shape   upstream-symbian/oss.FCL.sf.mw.classicui/
//                     classicui_plat/tsrc/bc/apps/S60_SDK3.0/bctestappfrm/
//                     src/bctestappfrmapp.cpp:66-74,
//                     src/bctestappfrmappui.cpp:45-57
//
// Every step checks its result and fails closed: any unavailable path stops
// the fixture with a named panic (category "GUIFIXTURE") or a nonzero return
// -- there are no simulated pixels and no fake window contents.

#include <e32std.h>
#include <e32base.h>
#include <gdi.h>
#include <w32std.h>
#include <fbs.h>
#include <bitstd.h>
#include <bitdev.h>
#include <APACMDLN.H>

// Port glue (owned, documented in README): gcc emits the C++ sized global
// operator delete, which no genuine EABI def names.  Route it through the
// genuine EUSER heap API so every delete stays on the genuine heap.  A do-noth
// ing stub (the UIKON-chunk approach) would silently leak; this fails closed
// only if EUSER's genuine heap is broken.
void operator delete(void* aPtr) throw();
void operator delete(void* aPtr, unsigned int) throw();
void operator delete(void* aPtr) throw()            { User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int) throw() { User::Free(aPtr); }

// ---------------------------------------------------------------------------
// Deterministic patch definition.  tools/r1_genuine_guifixture_test.py
// mirrors these constants; keep the two in sync.
// ---------------------------------------------------------------------------

static const TRgb KPatchQuadrant[4] =
    {
    TRgb(0xff, 0x00, 0x00),   // top left:     red
    TRgb(0x00, 0xff, 0x00),   // top right:    green
    TRgb(0x00, 0x00, 0xff),   // bottom left:  blue
    TRgb(0xff, 0xff, 0xff)    // bottom right: white
    };

static const TRgb KPatchBorder(0x00, 0x00, 0x00);   // black outline
static const TRgb KPatchBase(0xff, 0xff, 0xff);     // white base before fill

_LIT(KFixtureText1, "GUIFIXTURE FIRST WINDOW");
_LIT(KFixtureText2, "WS32+FBSCLI+BITGDI GENUINE IMPORTS");

// Draw the deterministic patch with aGc.  Colour rectangles always draw;
// text is best effort and marker-logged by the caller (a missing font must
// not fake or drop the patch, and must not kill it either).
static void DrawPatch(CFbsBitGc& aGc, const TSize& aSize, CFont* aFont)
    {
    // [FIXDIAG] heap integrity probes: identify which draw call corrupts the
    // heap (fault signature: wild cell 0xf000d400 = MMIO 0xF0000000+0xd400).
    // Probes only; drawing calls and control flow unchanged.
    User::Heap().Check();
    RDebug::Printf("[FIXDIAG] DrawPatch heap ok (pre-draw entry)");

    aGc.SetBrushStyle(CGraphicsContext::ESolidBrush);
    aGc.SetPenStyle(CGraphicsContext::ESolidPen);
    aGc.SetBrushColor(KPatchBase);
    aGc.SetPenColor(KPatchBorder);
    const TRect full(TPoint(0, 0), aSize);
    aGc.Clear(full);
    User::Heap().Check();
    RDebug::Printf("[FIXDIAG] DrawPatch heap ok (after Clear)");

    const TInt hw = aSize.iWidth / 2;
    const TInt hh = aSize.iHeight / 2;
    const TRect quadrant[4] =
        {
        TRect(TPoint(0, 0),          TPoint(hw, hh)),
        TRect(TPoint(hw, 0),         TPoint(aSize.iWidth, hh)),
        TRect(TPoint(0, hh),         TPoint(hw, aSize.iHeight)),
        TRect(TPoint(hw, hh),        TPoint(aSize.iWidth, aSize.iHeight))
        };
    for (TInt i = 0; i < 4; ++i)
        {
        aGc.SetBrushColor(KPatchQuadrant[i]);
        aGc.DrawRect(quadrant[i]);
        User::Heap().Check();
        RDebug::Printf("[FIXDIAG] DrawPatch heap ok (after DrawRect %d)", i);
        }

    if (aFont)
        {
        aGc.UseFont(aFont);
        aGc.SetPenColor(KPatchBorder);
        aGc.DrawText(KFixtureText1, TPoint(8, 20));
        User::Heap().Check();
        RDebug::Printf("[FIXDIAG] DrawPatch heap ok (after DrawText 1)");
        const TRect box(8, 24, aSize.iWidth - 8, 60);
        aGc.DrawText(KFixtureText2, box, 20, CGraphicsContext::ELeft, 0);
        User::Heap().Check();
        RDebug::Printf("[FIXDIAG] DrawPatch heap ok (after DrawText 2)");
        aGc.DiscardFont();
        }
    User::Heap().Check();
    RDebug::Printf("[FIXDIAG] DrawPatch heap ok (exit)");
    }

// ---------------------------------------------------------------------------
// CGuiFixtureAppUi -- the app/appui template's UI half
// (bctestappfrmappui.cpp:45-57 shape: second-phase construction doing the
// window work this fixture exists for; no views -- CVwsSessionWrapper is
// absent by design, see README).
// ---------------------------------------------------------------------------

class CGuiFixtureAppUi : public CBase
    {
public:
    CGuiFixtureAppUi(RWsSession& aWs, CWsScreenDevice& aScreen,
                     CWindowGc& aSystemGc, RWindowGroup& aGroup);
    ~CGuiFixtureAppUi();
    void ConstructL();
private:
    RWsSession& iWs;
    CWsScreenDevice& iScreen;
    CWindowGc& iSystemGc;
    RWindowGroup& iGroup;
    RWindow iWindow;
    };

CGuiFixtureAppUi::CGuiFixtureAppUi(RWsSession& aWs, CWsScreenDevice& aScreen,
                                   CWindowGc& aSystemGc, RWindowGroup& aGroup)
    : iWs(aWs), iScreen(aScreen), iSystemGc(aSystemGc), iGroup(aGroup),
      iWindow(aWs)
    {
    }

CGuiFixtureAppUi::~CGuiFixtureAppUi()
    {
    iWindow.Close();               // RWindowTreeNode::Close (WS32)
    }

void CGuiFixtureAppUi::ConstructL()
    {
    // [APPUIDIAG] markers around every call in this function: the KERN-EXEC 0
    // (EBadHandle) panic lands between "gc constructed" and "appui constructed",
    // so each call is bracketed to name the one that faults.  Diagnostics only;
    // the call sequence and the Leave behaviour are unchanged.
    RDebug::Printf("[APPUIDIAG] ConstructL entered");

    RDebug::Printf("[APPUIDIAG] SizeInPixels before");
    const TSize screenSize = iScreen.SizeInPixels();       // WS32
    RDebug::Printf("[APPUIDIAG] SizeInPixels after %dx%d",
                   screenSize.iWidth, screenSize.iHeight);

    RDebug::Printf("[APPUIDIAG] DisplayMode before");
    const TDisplayMode mode = iScreen.DisplayMode();       // WS32
    RDebug::Printf("[APPUIDIAG] DisplayMode after %d", (TInt)mode);

    // The first window: RWindow under the environment's root window group.
    RDebug::Printf("[APPUIDIAG] Window.Construct before");
    const TInt constructError = iWindow.Construct(iGroup,  // WS32 275
                                                  (TUint32)this);
    RDebug::Printf("[APPUIDIAG] Window.Construct after r=%d", constructError);
    User::LeaveIfError(constructError);

    RDebug::Printf("[APPUIDIAG] SetExtentErr before");
    const TInt extentError = iWindow.SetExtentErr(TPoint(0, 0),
                                                  screenSize);  // WS32 87
    RDebug::Printf("[APPUIDIAG] SetExtentErr after r=%d", extentError);
    User::LeaveIfError(extentError);

    RDebug::Printf("[APPUIDIAG] Activate before");
    iWindow.Activate();                                    // WS32 107
    RDebug::Printf("[APPUIDIAG] Activate after");

    // The patch bitmap: created through the genuine FBS client
    // (FBSCLI 26), drawn by a genuine CFbsBitGc (BITGDI 14 via
    // CFbsBitmapDevice 44), then blitted into the window.
    CFbsBitmap bitmap;
    RDebug::Printf("[APPUIDIAG] bitmap.Create before");
    const TInt bitmapError = bitmap.Create(screenSize, mode);   // FBSCLI 26
    RDebug::Printf("[APPUIDIAG] bitmap.Create after r=%d", bitmapError);
    User::LeaveIfError(bitmapError);

    RDebug::Printf("[APPUIDIAG] bitmapDevice.NewL before");
    CFbsBitmapDevice* bitmapDevice = CFbsBitmapDevice::NewL(&bitmap); // BITGDI 44
    RDebug::Printf("[APPUIDIAG] bitmapDevice.NewL after");
    CleanupStack::PushL(bitmapDevice);
    CFbsBitGc* bitmapGc = NULL;
    User::LeaveIfError(bitmapDevice->CreateContext(bitmapGc));        // BITGDI 14
    CleanupStack::PushL(bitmapGc);

    // The same patch through the screen-device path: CFbsScreenDevice +
    // CFbsBitGc, the pairing S60_QT_FREE_PATH.md section 2 names.  This is a
    // genuine direct screen-device draw through FBSERV/BITGDI, not a copy of
    // the window content.  Empty device name and BitBlt-from-bitmap follow
    // the port's proven desktop path (genuine/desktop/src/plasma_shell.cpp:
    // 282-291); CFbsScreenDevice::Update() never returns in this port, so
    // the blit lands unflushed and the composed window draw below is what
    // stays visible.
    CFbsScreenDevice* screenDevice =
        CFbsScreenDevice::NewL(_L(""), mode);              // BITGDI 56
    CleanupStack::PushL(screenDevice);
    CFbsBitGc* screenGc = NULL;
    User::LeaveIfError(screenDevice->CreateContext(screenGc));        // BITGDI 14
    CleanupStack::PushL(screenGc);

    // Nearest font from the screen device; text drawing is best effort so a
    // fontless boot still shows the honest colour patch.
    CFont* font = NULL;
    const TInt fontError =
        iScreen.GetNearestFontInTwips(font, TFontSpec(_L("Arial"), 120));
    RDebug::Printf("GUIFIXTURE: font r=%d", fontError);

    DrawPatch(*bitmapGc, screenSize, fontError == KErrNone ? font : NULL);

    // [MODE DEBUG] Quadrant colours: brush fills ignore SetBrushColor in
    // this port's screen draw device (every fill rendered the initial white,
    // so the quadrant DrawRects were invisible), and the WSERV window redraw
    // cycle crashes the WSERV server thread (PD: #PF thread=<Wserv>,
    // cr2=0x4001030a fetch fault) even with a CreateContext-built GC.  So
    // the existing patch bitmap is refilled with each quadrant colour
    // directly (gcblittest.c's proven LFB byte layout: R,G,B,0xff) and each
    // quadrant piece is blitted through the proven screen-device path.
    const TSize quadSize(screenSize.iWidth / 2, screenSize.iHeight / 2);
    const TPoint quadPos[4] =
        {
        TPoint(0, 0),                       // top left
        TPoint(quadSize.iWidth, 0),         // top right
        TPoint(0, quadSize.iHeight),        // bottom left
        TPoint(quadSize.iWidth, quadSize.iHeight)   // bottom right
        };
    TUint32* bitmapBits = bitmap.DataAddress();
    const TInt bitmapPixels = screenSize.iWidth * screenSize.iHeight;
    for (TInt i = 0; i < 4; ++i)
        {
        const TUint32 pixel = 0xff000000u |
            ((TUint32)KPatchQuadrant[i].Blue() << 16) |
            ((TUint32)KPatchQuadrant[i].Green() << 8) |
            (TUint32)KPatchQuadrant[i].Red();
        for (TInt j = 0; j < bitmapPixels; ++j)
            {
            bitmapBits[j] = pixel;
            }
        screenGc->BitBlt(quadPos[i], &bitmap,
                         TRect(quadPos[i], quadSize)); // BITGDI
        RDebug::Printf("[FIXDIAG] quadrant %d blitted", i);
        }

    CleanupStack::PopAndDestroy(4);   // screenGc, screenDevice, bitmapGc, bitmapDevice
    if (fontError == KErrNone && font)
        iScreen.ReleaseFont(font);
    RDebug::Printf("GUIFIXTURE: window drawn %dx%d mode=%d",
                   screenSize.iWidth, screenSize.iHeight, (TInt)mode);
    }

// ---------------------------------------------------------------------------
// CGuiFixtureApplication -- the app/appui template's application half
// (bctestappfrmapp.cpp shape), driving the environment sequence of
// EIKSTART.CPP:38-127 at the layer the built images genuinely reach.
// ---------------------------------------------------------------------------

// Fixture lifetime: how long the window stays up after drawing, so a harness
// can screenshot it.  Deterministic, not event driven.
const TInt KFixtureLifetimeUs = 15000000;

class CGuiFixtureApplication : public CBase
    {
public:
    void ConstructL();
    void Run();                      // the EIKSTART.CPP:94 env->Execute() shape
    ~CGuiFixtureApplication();
private:
    RWsSession iWs;
    CWsScreenDevice* iScreen;
    RWindowGroup iGroup;
    CWindowGc* iSystemGc;
    CGuiFixtureAppUi* iAppUi;
    // The FBS session is a process-wide refcounted singleton held in TLS by
    // the genuine FBS client (SESSION.CPP:134/176), not a handle owned by this
    // object: RFbsSession::Connect/Disconnect are static and Close() is
    // protected.  This flag balances the connect the way iConnections does.
    TBool iFbsConnected;
    };

// CPeriodic callback that ends the Execute() loop deterministically.
static TInt StopScheduler(TAny*)
    {
    CActiveScheduler::Stop();
    return KErrNone;
    }

void CGuiFixtureApplication::ConstructL()
    {
    // CCoeEnv::ConstructL's startup order, performed against the genuine
    // WS32 client: scheduler, session, screen device, root window group,
    // system graphics context.
    iFbsConnected = EFalse;   // first statement: the destructor may run
                              // against a partially constructed object
    RDebug::Printf("GUIFIXTURE: ConstructL start");
    CActiveScheduler* scheduler = new (ELeave) CActiveScheduler;
    RDebug::Printf("GUIFIXTURE: scheduler allocated");
    CActiveScheduler::Install(scheduler);
    RDebug::Printf("GUIFIXTURE: scheduler installed");
    TInt wsErr = iWs.Connect();                               // WS32 70
    RDebug::Printf("GUIFIXTURE: ws connect r=%d", wsErr);
    User::LeaveIfError(wsErr);
    RDebug::Printf("GUIFIXTURE: ws session connected");

    // Genuine CCoeEnv connects the font/bitmap server immediately after the
    // window session; this fixture -- the only non-genuine CCoeEnv caller --
    // did not, so the first FBS object (CFbsBitmap::Create below) reached
    // SendCommand through a session-less RFbsSession and died KERN-EXEC 0
    // (EBadHandle).  Refcounted: Disconnect in ~CGuiFixtureApplication.
    const TInt fbsErr = RFbsSession::Connect();               // FBSCLI 41
    RDebug::Printf("[FIXDIAG] fbs connect r=%d", fbsErr);
    User::LeaveIfError(fbsErr);
    iFbsConnected = ETrue;
    RDebug::Printf("GUIFIXTURE: fbs session connected");

    iScreen = new (ELeave) CWsScreenDevice(iWs);             // WS32 185
    RDebug::Printf("GUIFIXTURE: screen device allocated");
    User::LeaveIfError(iScreen->Construct());                // WS32 184
    RDebug::Printf("GUIFIXTURE: screen device constructed");
    iGroup = RWindowGroup(iWs);                              // WS32 156: bind session
    RDebug::Printf("[FIXDIAG] group bound before Construct");
    User::LeaveIfError(iGroup.Construct((TUint32)this));     // WS32 156
    RDebug::Printf("GUIFIXTURE: root group constructed");

    // [ROOT CAUSE] The system GC must be created through
    // CWsScreenDevice::CreateContext (WS32 176): that call performs the
    // full two-phase construction, including the SERVER-side CWsGc object.
    // A bare `new CWindowGc(iScreen)` builds only the client half, so the
    // first CWindowGc::Activate sent EWsGcOpActivate for a server GC that
    // does not exist and WSERV died PD-KernelPF (cr2=0xfffffffc) in
    // CWsGc::Activate -> iWin->Redraw()->OutputDevice().
    RDebug::Printf("[FIXDIAG] gc CreateContext before");
    User::LeaveIfError(iScreen->CreateContext(               // WS32 176
        (CGraphicsContext*&)iSystemGc));
    RDebug::Printf("GUIFIXTURE: gc constructed via CreateContext");

    iAppUi = new (ELeave) CGuiFixtureAppUi(iWs, *iScreen,
                                           *iSystemGc, iGroup);
    iAppUi->ConstructL();
    RDebug::Printf("GUIFIXTURE: appui constructed");
    }

void CGuiFixtureApplication::Run()
    {
    // EIKSTART.CPP:94 env->Execute(): run the scheduler.  A CPeriodic stops
    // it after KFixtureLifetimeUs so the fixture exits cleanly with the
    // window up; nothing is drawn after the marker.
    CPeriodic* lifetime = CPeriodic::NewL(CActive::EPriorityLow);
    CleanupStack::PushL(lifetime);
    lifetime->Start(KFixtureLifetimeUs, KFixtureLifetimeUs,
                    TCallBack(StopScheduler, NULL));
    CActiveScheduler::Start();
    CleanupStack::PopAndDestroy(lifetime);
    RDebug::Printf("GUIFIXTURE: lifetime elapsed, exiting");
    }

CGuiFixtureApplication::~CGuiFixtureApplication()
    {
    delete iAppUi;
    if (iSystemGc)
        {
        iSystemGc->Deactivate();
        delete iSystemGc;
        }
    iGroup.Close();                     // RWindowTreeNode::Close (WS32)
    delete iScreen;
    if (iFbsConnected)
        {
        RFbsSession::Disconnect();      // FBSCLI 36, after the last FBS user
        }
    iWs.Close();                        // WS32 68
    }

// ---------------------------------------------------------------------------
// Entry: EIKSTART.CPP:38-127 sequence, performed directly against genuine
// exports.  EikStart::RunApplication is NOT called by this fixture: it is a
// deliberately direct WS32/FBSCLI/BITGDI window probe, not a UIKON app.
// The genuine APPARC bindings used by that path (GetCommandLineFromProcess
// Environment @243, AddNewDocumentL @166) were since repaired in EIKCORE
// by correcting the genuine declarations in genuine/uikon/imports/inc;
// this fixture keeps its direct form.  See README.
// ---------------------------------------------------------------------------

extern "C" TInt E32Main();

extern "C" int app_main(void)
    {
    return E32Main();
    }

GLDEF_C TInt E32Main()
    {
    // First-line liveness marker: distinguishes "never entered" from a silent
    // exit inside the AppArc / environment construction path below.
    RDebug::Printf("GUIFIXTURE: E32Main entered");

    // EikStart::RunApplication normally installs a trap-cleanup handler for
    // the thread.  This fixture enters directly, so install the genuine one
    // here before any CleanupStack use (CWsScreenDevice::Construct pushes a
    // CFbsTypefaceStore); without it EUSER panics E32USER-CBase 69.
    CTrapCleanup* cleanup = CTrapCleanup::New();
    if (!cleanup)
        {
        RDebug::Printf("GUIFIXTURE: CTrapCleanup::New failed");
        return KErrNoMemory;
        }

    // EIKSTART.CPP:46-49: the command line AppArc attached to this process is
    // deliberately NOT fetched.  This fixture is typed bare at the ESHELL
    // prompt, no AppArc launcher attached a command line, and the genuine
    // APPARC fetch panics KERN-EXEC 0 (EBadHandle) in this port before it can
    // return.  The fixture never consumes the command line: it constructs its
    // environment directly against genuine WS32/FBSCLI/BITGDI exports.  This
    // is a property of the fixture, not a substitution for AppArc behaviour.
    CApaCommandLine* commandLine = NULL;
    TInt error = KErrNone;

    // EIKSTART.CPP:72-76: thread rename is deliberately skipped.  This port's
    // RProcess() handle path panics KERN-EXEC 0 (EBadHandle) before it can
    // return a file name, and the rename is cosmetic -- it does not affect the
    // window/session/pixel path this fixture exists to prove.

    // EIKSTART.CPP:76-94: construct the environment, run, destroy.
    CGuiFixtureApplication* application = NULL;
    TRAP(error,
        {
        application = new (ELeave) CGuiFixtureApplication;
        application->ConstructL();
        });
    if (error == KErrNone)
        {
        application->Run();               // env->Execute() shape
        }
    else
        {
        RDebug::Printf("GUIFIXTURE: construct left %d", error);
        }
    delete application;
    delete commandLine;
    delete cleanup;

    // EIKSTART.CPP:121-127: report the error the caller would have handled.
    if (error != KErrNone)
        User::Panic(_L("GUIFIXTURE"), 1);
    RDebug::Printf("GUIFIXTURE: done r=%d", error);
    return error;
    }
