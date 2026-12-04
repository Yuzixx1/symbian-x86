// port_shims.cpp -- x86/PC port glue for the genuine BAKSRV build.
// PORT GLUE, not Symbian source.  Nothing here implements server behaviour.
//
// 1. Global operator delete.  The genuine EUSER.DLL in this workspace exports
//    no operator new/delete (kernelhwsrv/kernel/eka/bx86gcc/euseru.def has no
//    _Znwj/_ZdlPv/_ZdaPv entry), so the freeing deletes the genuine sources
//    emit (CBaBackupServer / CBaServBackupSession / CShutdownServer in
//    Baksrv.cpp, the BSUL CClientMessage framework) have no provider.
//    Allocation needs no shim: the genuine e32base.h new(ELeave) already
//    compiles to User::AllocZL, a real EUSER import.  These deletes pair with
//    it exactly -- User::Free, the genuine counterpart of the allocator the
//    allocation already uses (same shape as
//    genuine/featmgrserver/imports/port_shims.cpp).
// 2. E32MissingExportTrap(), the shared target for genuine export slots this
//    tree cannot implement (typeinfo objects with -fno-rtti); it panics with
//    the ordinal asked for (same shape as genuine/bafl/imports/port_shims.cpp).
#include <e32std.h>
#include <e32base.h>

// --- allocation --------------------------------------------------------------
void operator delete(void* aPtr)                    { if (aPtr) User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int)       { if (aPtr) User::Free(aPtr); }
void operator delete[](void* aPtr)                   { if (aPtr) User::Free(aPtr); }
void operator delete[](void* aPtr, unsigned int)     { if (aPtr) User::Free(aPtr); }

// --- trapped export slots ----------------------------------------------------
_LIT(KE32MissingExportCategory, "E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KE32MissingExportCategory, aOrdinal);
	}
