// port_shims.cpp -- x86/PC port glue for the genuine FBSERV/SCDV build.
//
// NOT Symbian source.  Three things live here, all because the port is a
// freestanding EKA2 userspace with no C++ runtime, no HAL.DLL and no separate
// EUSER allocator library:
//
//  1. operator new/delete over a static arena.  EUSER.DLL exports no
//     operator new/delete and the port installs no RAllocator on user threads,
//     so the images are linked freestanding (same solution as
//     genuine/gdi/imports/port_shims.cpp and genuine/ewsrv/ewsrv_shims.cpp).
//  2. E32MissingExportTrap(), the shared target for export slots that no
//     source in this tree implements (see ../build_fbs.py NO_SOURCE_TRAP_*).
//  3. Dll::Tls/SetTls/FreeTls bound to the genuine UserSvr::Dll*Tls
//     primitives, keyed on FBSERV's own UID3: the staged EUSER.DLL does not
//     export the wrappers, and FBSERV/SCDV reference them for per-image
//     storage that has to be per-thread and per-process, not one flat static.
//
// There is deliberately NO file-server substitute here.  RFs::Connect and the
// RFile calls FBSERV's font-file path makes resolve to the genuine EFSRV client
// (build_fbs.py PROVIDER_DEFS "efsrv",
// kernelhwsrv/userlibandfileserver/fileserver/eabi/efsrvu.def).  A local
// "Connect returns KErrNone" was a fake success: it leaves the session handle
// unbound, so any code that then traverses the session -- the GUIFIXTURE
// KERN-EXEC 0 class, where RFbsSession::DoConnect reaches RFs::ShareProtected on
// handle 0 -- faults in the kernel instead of getting an error back.  Bound to
// the genuine client, Connect fails closed when no file server answers and the
// caller sees the error, exactly as on hardware.  This is the same fix
// genuine/gdi/imports/port_shims.cpp carries for the graphics images.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>

// -- 1. heap -----------------------------------------------------------------
static char   sArena[512 * 1024];
static unsigned sArenaUsed = 0;

static void* ArenaAlloc(unsigned aSize)
	{
	unsigned n = (aSize + 7u) & ~7u;
	if (!n || sArenaUsed + n > sizeof(sArena))
		return 0;
	void* p = &sArena[sArenaUsed];
	sArenaUsed += n;
	return p;
	}

void* operator new(unsigned int aSize)              { return ArenaAlloc(aSize); }
void* operator new[](unsigned int aSize)            { return ArenaAlloc(aSize); }
void operator delete(void*)                         { }
void operator delete(void*, unsigned int)           { }
void operator delete[](void*)                       { }
void operator delete[](void*, unsigned int)         { }

// -- 2. trapped genuine export slots ----------------------------------------
_LIT(KMissingExportCategory,"E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KMissingExportCategory,aOrdinal);
	}

// -- 3. thread-local storage -------------------------------------------------
// Genuine implementation: kernelhwsrv/kernel/eka/euser/epoc/up_dll_tls.cpp,
// which keys its slot on MODULE_HANDLE.  EUSER's x86-GCC export list exports
// the UserSvr::Dll*Tls primitives (bx86gcc/euseru.def 1232/1237/1210) but not
// the wrappers, and a statically-linked PE2 image here has no module handle to
// hand them, so the wrappers are bound to the genuine entry points with this
// image's own UID3 -- the same recipe as genuine/wserv/imports/port_shims.cpp
// (WS32), genuine/ecom and genuine/featmgr.
//
// Keyed rather than static because resident DLL data is one arena: a static
// slot is the same for every process that loaded the image, so one process's
// RFbsSession* (sfbs/SESSION.CPP keeps it in Dll::Tls) was read by another and
// its handle resolved against the wrong handle table -- KERN-EXEC 0
// (EBadHandle).  The key is per-image as well, because the thread's
// RArray<STls> signs on the handle (uc_data.cpp): one slot per handle.
//
// 0x10003A16 is FBSERV.E32's UID3 (FBSERV.MMP).  SCDV.DLL compiles this file
// too and keeps nothing in Dll::Tls.  Unique against ECOM (0), WS32
// (0x10003B21), FEATMGR (0x10005A2B) and FBSCLI (0x10003A15).
static const TInt KPortModuleKey = 0x10003A16;   // FBSERV.E32 UID3

TAny* Dll::Tls()
	{
	return UserSvr::DllTls(KPortModuleKey);
	}

TInt Dll::SetTls(TAny* aPtr)
	{
	return UserSvr::DllSetTls(KPortModuleKey, aPtr);
	}

void Dll::FreeTls()
	{
	UserSvr::DllFreeTls(KPortModuleKey);
	}

