// surfaceupdate_stub.cpp -- link-only stub for SURFACEUPDATECLIENT.
//
// graphicsdeviceinterface/screendriver/sgeneric/scdraw.h declares a
// RSurfaceUpdateSession member unconditionally and scnew.cpp calls it from
// CScreenDeviceHelper even though the *GCE* path
// (generic.mmp MACRO SYMBIAN_GRAPHICS_GCE) is not built here: the port has no
// surface-update server, and generic.mmp names surfaceupdateclient.lib only
// under #ifdef SYMBIAN_BUILD_GCE.  The component source exists in the tree
// (graphicscomposition/surfaceupdate/src) but that is a separate chunk's
// component, so this port stubs the session instead.
//
// Connect() returns KErrNone: CScreenDeviceHelper::Construct() (scnew.cpp:327)
// treats a failed Connect() as a hard error and fails CFbsScreenDevice::NewL,
// which used to leave WSERV's InitScreenL with KErrNotSupported.  On success it
// checks iDisplay->SurfaceId(); with no real surface manager that call yields a
// NULL surface id, so iHasChunk stays EFalse and the driver still uses the
// absolute HAL::Get(EDisplayMemoryAddress) path that vbe/scdv_vbe.cpp answers
// from the VBE LFB -- exactly the intended design for a driver that owns the
// whole framebuffer.  Update()/SubmitUpdate() remain no-ops: with iHasChunk
// EFalse the driver never takes the compositor hand-off path.
#include <e32std.h>
#include <e32base.h>
#include <graphics/surface.h>
#include <graphics/surfaceupdateclient.h>

RSurfaceUpdateSession::RSurfaceUpdateSession() { }

TInt RSurfaceUpdateSession::Connect(TInt /*aMessageSlots*/)
	{ return KErrNone; }

void RSurfaceUpdateSession::Close() { }

void RSurfaceUpdateSession::NotifyWhenAvailable(TRequestStatus& aStatus)
	{ aStatus = KErrNotSupported; }

void RSurfaceUpdateSession::CancelAllUpdateNotifications() { }

TInt RSurfaceUpdateSession::SubmitUpdate(TInt /*aScreen*/,
		const TSurfaceId& /*aSurface*/, TInt /*aFlags*/,
		const TRegion* /*aRegion*/)
	{ return KErrNotSupported; }
