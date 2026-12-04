// ws32_client_base.cpp -- the one window-server body APSERV cannot import.
// PORT GLUE, not Symbian source.
//
// The window-server SESSION is deliberately NOT here any more.  RWsSession's
// constructor, Connect() and Close() resolve to the genuine WS32 client
// (build_aplist.py PROVIDER_DEFS "ws32",
// oss.FCL.sf.os.graphics/windowing/windowserver/eabi/WS322U.DEF).  A local
// "Connect returns KErrNone" was a fake success: it reports a session that does
// not exist, so every later WS32 call would send on handle 0 and come back
// EBadHandle (or fault in the kernel for a session-share op).  Bound to WS32,
// Connect fails closed when no window server answers and the caller sees the
// error, exactly as on hardware.  CApaAppArcServer still holds `RWsSession
// iWsSession` (apserv/apsserv.h:181) and the shipped sources contain no call
// site for the inline WsSession(), so nothing connects today -- the difference
// is that a future caller can no longer be lied to.
//
// MWsClientClass::MWsClientClass() stays: it is the SDK's client base
// constructor, its definition lives in the reference SDK's w32std.cpp which is
// not in this tree, and WS322U.DEF exports no MWsClientClass at all, so it
// cannot be bound to the provider.  It is an empty base construction (the
// session-buffer pointer member stays null) and claims nothing.
#include <e32std.h>
#include <e32base.h>
#include <w32std.h>

EXPORT_C MWsClientClass::MWsClientClass()
	{
	}
