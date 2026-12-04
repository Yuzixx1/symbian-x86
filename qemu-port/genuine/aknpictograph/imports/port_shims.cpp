// port_shims.cpp -- x86/PC port glue for the genuine AKNPICTOGRAPH build.
// PORT GLUE, not Symbian source.  Kept to what an image with this MMP's one
// source actually needs.
//
// The genuine EUSER.DLL in this workspace exports no operator new/delete
// (kernelhwsrv/kernel/eka/bx86gcc/euseru.def has no _Znwj/_ZdlPvj entry), so
// the freeing delete that CAknPictographInterface::~CAknPictographInterface
// emits for `delete iInterface' has no provider.  Allocation needs no shim:
// the genuine e32base.h new(ELeave) already compiles to User::AllocZL, a real
// EUSER import (ordinal 654).  These deletes therefore pair with it exactly --
// User::Free (EUSER ordinal 644), the genuine counterpart of the allocator the
// allocation already uses.  Nothing is reimplemented and nothing is leaked.
#include <e32base.h>

void operator delete(void* aPtr)                    { User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int)      { User::Free(aPtr); }
void operator delete[](void* aPtr)                  { User::Free(aPtr); }
void operator delete[](void* aPtr, unsigned int)    { User::Free(aPtr); }
