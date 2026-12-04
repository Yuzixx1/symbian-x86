// port_shims.cpp -- x86/PC port glue for the genuine FEATMGR build.
// PORT GLUE, not Symbian source.  Two things, each named with what is missing
// and why.  Nothing here reimplements Feature Manager behaviour, invents a
// feature answer or touches feature state.
//
// 1. Global operator delete.  The genuine EUSER.DLL in this workspace exports
//    no operator new/delete (kernelhwsrv/kernel/eka/bx86gcc/euseru.def has no
//    _Znwj/_ZdlPvj entry), so the freeing deletes the client sources emit
//    (CFeatMgrTlsData / TFeatMgrResourceTester destruction, TFeatureEntry
//    arrays) have no provider.  Allocation needs no shim: the genuine e32base.h
//    new(ELeave) already compiles to User::AllocZL, a real EUSER import
//    (ordinal 654).  These deletes therefore pair with it exactly -- User::Free
//    (ordinal 644), the genuine counterpart of the allocator the allocation
//    already uses.  Nothing is leaked and no allocator is invented.
//
// 2. Dll::{Tls,SetTls}.  Genuine implementation:
//    kernelhwsrv/kernel/eka/euser/epoc/up_dll_tls.cpp, which keys its
//    thread-local slot on MODULE_HANDLE -- the loaded module's image address.
//    EUSER's x86-GCC export list exports only the UserSvr::Dll*Tls primitives
//    (bx86gcc/euseru.def ordinals 1232/1237), not these wrappers, and a
//    statically-linked PE2 image in this port has no module handle to hand
//    them.  So the wrappers are bound directly to the genuine UserSvr entry
//    points, keyed on this image's own UID3 -- the same recipe and the same
//    reasoning as genuine/wserv/imports/port_shims.cpp (KPortModuleKey =
//    WS32.DLL UID3).
//
//    The key has to be per-image: DThread::SetTls stores into RArray<STls>
//    (kernelhwsrv/kernel/eka/kernel/sthread.cpp:1246) whose signed key is
//    STls::iHandle, so only ONE slot can exist per handle value in a thread.
//    FEATMGR keeps CFeatMgrTlsData* there (featmgr.cpp:41/88), which is
//    per-image state, so 0x10005A2B (FEATMGR.DLL's UID3 from featmgr.mmp) is
//    used and collides with no other ported image (ECOM keys on 0, WS32 on
//    0x10003B21).  Two loads of this same image in one thread would share the
//    slot, which is the genuine "TLS may survive an unload" caveat, not a
//    port bug.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>

// --- allocation --------------------------------------------------------------
void operator delete(void* aPtr)                    { if (aPtr) User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int)      { if (aPtr) User::Free(aPtr); }
void operator delete[](void* aPtr)                  { if (aPtr) User::Free(aPtr); }
void operator delete[](void* aPtr, unsigned int)    { if (aPtr) User::Free(aPtr); }

// --- DLL thread-local storage -------------------------------------------------
static const TInt KPortModuleKey = 0x10005A2B;   // FEATMGR.DLL UID3 (featmgr.mmp)

TAny* Dll::Tls()
	{
	return UserSvr::DllTls(KPortModuleKey);
	}

TInt Dll::SetTls(TAny* aPtr)
	{
	return UserSvr::DllSetTls(KPortModuleKey, aPtr);
	}
