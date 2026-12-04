// port_shims.cpp -- x86/PC port glue for the genuine AKNPICTOGRAPHIMPL build.
// PORT GLUE, not Symbian source.  Kept to what the seven genuine units of
// AknPictographImpl.mmp actually need.
//
// The genuine EUSER.DLL in this workspace exports no global operator delete
// (kernelhwsrv/kernel/eka/bx86gcc/euseru.def has no _ZdlPv entry), so the
// `delete' expressions the genuine sources emit have no provider.  Allocation
// needs no shim: e32base.h's global operator new / operator new(ELeave) are
// inline and compile to the real EUSER imports User::Alloc (ordinal 646),
// User::AllocL (651) and User::AllocZL (654); CBase member operator new is the
// same family.  These deletes therefore pair with them exactly -- User::Free
// (EUSER ordinal 644), the genuine counterpart of the allocator the allocation
// already uses.  Nothing is reimplemented and nothing is leaked.
#include <e32base.h>

void operator delete(void* aPtr)                    { User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int)      { User::Free(aPtr); }
void operator delete[](void* aPtr)                  { User::Free(aPtr); }
void operator delete[](void* aPtr, unsigned int)    { User::Free(aPtr); }
