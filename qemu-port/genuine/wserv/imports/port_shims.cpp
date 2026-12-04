// port_shims.cpp -- the few symbols the genuine window-server images need that
// neither EUSER's x86-GCC export list nor any source in this tree provides.
//
// Each shim names exactly what is missing and why; nothing here reimplements
// window-server behaviour.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>

// --- Dll::{Tls,SetTls,FreeTls} ---------------------------------------------
// Genuine implementation: kernelhwsrv/kernel/eka/euser/epoc/up_dll_tls.cpp,
// which keys its thread-local slot on MODULE_HANDLE == (TInt)_E32Dll, i.e. the
// loaded module's image address.  EUSER's x86-GCC export list (bx86gcc/
// euseru.def) exports only the UserSvr::Dll*Tls primitives, not these wrappers,
// and a statically-linked PE2 image in this port has no module handle to hand
// them, so the wrappers are bound directly to the genuine UserSvr entry points
// with the image's own UID3 as the key.  WS32 uses the slot for its live
// RWsBuffer list (nonnga/CLIENT/RBUFFER.CPP), which is exactly per-image state.
static const TInt KPortModuleKey = 0x10003B21;   // WS32.DLL UID3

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

// --- sized operator delete / plain operator new -----------------------------
// g++ emits `operator delete(void*, unsigned int)` for the deleting destructors
// in the genuine sources, and `operator new(unsigned int)` for non-CBase
// allocations (CBase's own new is the genuine EUSER one).  There is no C++
// runtime here (freestanding images, no libstdc++), so both forward to the
// genuine EUSER heap: User::Alloc/User::Free, which bx86gcc/euseru.def exports.
void operator delete(void* aPtr, unsigned int)
	{
	User::Free(aPtr);
	}

void* operator new(unsigned int aSize)
	{
	TAny* p = User::Alloc((TInt)aSize);
	if (!p)
		User::Leave(KErrNoMemory);
	return p;
	}

void* operator new[](unsigned int aSize)
	{
	TAny* p = User::Alloc((TInt)aSize);
	if (!p)
		User::Leave(KErrNoMemory);
	return p;
	}

// --- unimplemented export slots --------------------------------------------
// WS322U.DEF exports `_ZTI*` typeinfo objects that no source in this tree
// implements (the ARM/EABI build emitted them; these images are -fno-rtti).
// Their ordinals are preserved and their slots point here, so a caller that
// reaches one panics with its ordinal instead of jumping into whatever code
// happened to follow in the export directory.
extern "C" void WservMissingExportTrap(TInt aOrdinal)
	{
	RDebug::Printf("WS32: unimplemented export ordinal %d called\r\n",
				   (int)aOrdinal);
	User::Panic(_L("WS32EXPTRAP"), aOrdinal);
	}
