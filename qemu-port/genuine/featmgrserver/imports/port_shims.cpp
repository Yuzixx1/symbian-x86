// port_shims.cpp -- x86/PC port glue for the genuine FEATMGRSERVER build.
// PORT GLUE, not Symbian source.  Nothing here implements server behaviour,
// invents a feature answer or touches feature state.
//
// Global operator delete.  The genuine EUSER.DLL in this workspace exports no
// operator new/delete (kernelhwsrv/kernel/eka/bx86gcc/euseru.def has no
// _Znwj/_ZdlPv/_ZdaPv entry), so the freeing deletes the server sources emit
// (CFeatMgrServer / CFeatMgrSession / the scheduler and CTrapCleanup objects in
// featmgrstartup.cpp:RunServerL, TFeatureEntry arrays) have no provider.
// Allocation needs no shim: the genuine e32base.h new(ELeave) already compiles
// to User::AllocZL, a real EUSER import.  These deletes pair with it exactly --
// User::Free, the genuine counterpart of the allocator the allocation already
// uses.  Nothing is leaked and no allocator is invented.
#include <e32std.h>
#include <e32base.h>

// --- allocation --------------------------------------------------------------
void operator delete(void* aPtr)                    { if (aPtr) User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int)      { if (aPtr) User::Free(aPtr); }
void operator delete[](void* aPtr)                  { if (aPtr) User::Free(aPtr); }
void operator delete[](void* aPtr, unsigned int)    { if (aPtr) User::Free(aPtr); }
