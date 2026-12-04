// aknicon_mbm_glue.cpp -- PORT GLUE (genuine/eikctl/imports), not upstream source.
// Symlinked into genuine/eikdlg/imports, genuine/avkon/imports and
// genuine/eikalert/imports; every one of those chunk builds compiles
// imports/*.cpp into each of its images, so these bodies bind everywhere the
// stub pass used to bind zeros.
//
// ROOT CAUSE THIS REPAIRS (wfix1, MEASURED): EIKSRVS::EikAppUiServerThread
// panicked E32USER-CBase 63 (EClnPopAcrossLevels) inside the
// CEikServNotifyAlert construction bracket. The chain:
//   CEikServAppUi::ConstructL -> CEikServNotifyAlert::ConstructL
//   -> CEikDialog::ConstructSleepingDialogL(R_EIKSERV_NOTIFIER_DIALOG2)
//   -> StaticConstructL -> ConstructFromResourceL -> (dialog lines)
//   -> CAknPopupHeadingPane::ConstructFromResourceL (avkon)
//   -> CAknButton::NewL(R_AVKON_SCT_HEADING_CLOSE_BUTTON)
//   -> CAknButtonState::LoadButtonIcon -> TRAP_IGNORE(CreateButtonIconL(...))
//   -> CAknButtonState::CreateButtonIconL non-skin branch (AknButton.cpp):
//        AknIconUtils::CreateIconLC(bmp, mask, file, id, maskid);
//        aIcon = CGulIcon::NewL(bmp, mask);
//        CleanupStack::Pop(2);
// CreateIconLC had been satisfied by the zero-returning link stub, which
// pushes NOTHING, so the Pop(2) ran with the TRAP_IGNORE level marker on top
// of the cleanup stack and crossed it (kernelhwsrv ub_cln.cpp DoPop:
// IsLevelMarker -> EClnPopAcrossLevels). The same stub is linked into
// EIKSRVUI (LoadBitmapCursorsL), EIKDLG (EIKDPSEL.CPP), EIKCTL and AVKON;
// any caller with a resource icon panics identically.
//
// BIND THE GENUINE IMPLEMENTATION (the pattern every fix of this class has
// needed): the genuine AknIconUtils::CreateIconLC
// (uiresources/uigraphics/AknIcon/src/AknIconUtils.cpp:1061) always pushes
// the bitmap AND the mask onto the cleanup stack -- the mask even when NULL
// ("Push also mask in cleanup stack always, even if NULL") -- and for MBM
// bitmap ids the bitmaps are loaded during the call. The genuine body lives
// in AKNICON.DLL, which this port does not load (no icon server exists), so
// these bodies reproduce its cleanup-stack contract on the MBM path with the
// genuine FBSCLI: CFbsBitmap::Load(file, id, share) does the read, and every
// push uses CleanupStack::PushL(CBase*) so an unwound PopAndDestroy runs the
// genuine CFbsBitmap destructor. MIF ids (>= KMifIdFirst, mifconvdefs.h)
// leave KErrNotSupported: the icon server that would decode them is not
// running in this port.
//
// Header dependencies are the chunk prefix (e32std.h/e32base.h are
// force-included into every TU of all four chunk builds) plus the genuine
// <AknIconUtils.h> declaration and the genuine <fbs.h> CFbsBitmap; every
// chunk's include tree carries both (the eikalert build casefolds
// avkon/inc and fbs/inc into its generated tree).

#include <AknIconUtils.h>
#include <fbs.h>

// mifconvdefs.h: const int KMifIdFirst = 16384;
static const TInt KGlueMifIdFirst = 16384;

// AknIconUtils::CreateIconLC -- genuine contract (AknIconUtils.cpp:1061):
// both refs valid on return, both pushed (mask even when NULL); any failure
// leaves, the caller's TRAP unwinds and deletes what was pushed.
void AknIconUtils::CreateIconLC(CFbsBitmap*& aBitmap, CFbsBitmap*& aMask,
                                const TDesC& aFileName, TInt aBitmapId,
                                TInt aMaskId)
    {
    if (aBitmapId < 0 || aBitmapId >= KGlueMifIdFirst)
        User::Leave(KErrNotSupported);

    CFbsBitmap* bitmap = new (ELeave) CFbsBitmap();
    CleanupStack::PushL(bitmap);
    User::LeaveIfError(bitmap->Load(aFileName, aBitmapId, ETrue));

    CFbsBitmap* mask = NULL;
    if (aMaskId >= 0)
        {
        if (aMaskId >= KGlueMifIdFirst)
            User::Leave(KErrNotSupported);
        mask = new (ELeave) CFbsBitmap();
        CleanupStack::PushL(mask);
        User::LeaveIfError(mask->Load(aFileName, aMaskId, ETrue));
        }
    else
        {
        // genuine pushes the mask even when NULL
        CleanupStack::PushL(mask);
        }

    aBitmap = bitmap;
    aMask = mask;
    }

// AknIconUtils::CreateIconL(bmp, mask, ...) -- genuine body (AknIconUtils.cpp:80):
// CreateIconLC(...) followed by CleanupStack::Pop(2).
void AknIconUtils::CreateIconL(CFbsBitmap*& aBitmap, CFbsBitmap*& aMask,
                               const TDesC& aFileName, TInt aBitmapId,
                               TInt aMaskId)
    {
    CreateIconLC(aBitmap, aMask, aFileName, aBitmapId, aMaskId);
    CleanupStack::Pop(2);
    }

// AknIconUtils::CreateIconL(file, id) -- genuine body (AknIconUtils.cpp:121):
// loads with maskId -1, returns the bitmap, the NULL mask is dropped.
CFbsBitmap* AknIconUtils::CreateIconL(const TDesC& aFileName, TInt aBitmapId)
    {
    CFbsBitmap* bitmap = NULL;
    CFbsBitmap* mask = NULL;
    CreateIconL(bitmap, mask, aFileName, aBitmapId, -1);
    return bitmap;
    }
