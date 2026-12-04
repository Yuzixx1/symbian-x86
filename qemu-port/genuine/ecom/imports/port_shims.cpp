// port_shims.cpp -- the few E32 bodies the ECOM images need that belong to the
// port rather than to a genuine provider (see bafl_stub.cpp; stream/store calls
// now bind ESTOR.DLL ordinals as PE2 imports).
//
// PORT GLUE, not upstream source.  Two things:
//
// 1. Global operator delete.  Symbian declares the allocation operators in
//    e32base.h with inline bodies over User::Alloc; only the deallocation side
//    is a library symbol here, and the ECOM sources delete objects
//    (REComSession's cleanup paths), so it needs a body.  It frees through the
//    genuine EUSER heap, which is what the reference implementation does.
//
// 2. Dll::Tls / Dll::SetTls.  EUSER exports the mechanism (UserSvr::DllTls /
//    UserSvr::DllSetTls, ordinals 1232/1237 of bx86gcc/euseru.def) but the
//    wrapper normally reads a per-DLL TLS index the loader patches in at load
//    time, and this port's loader does not pass one.  Slot 0 is used, which is
//    correct for the single-DLL-per-slot case ECOM is (REComSession keeps its
//    process-wide state there via TlsData.cpp).  If two images ever needed
//    separate TLS in one process this would have to become a loader-provided
//    index -- it is a stand-in, and it is the only stand-in in this file.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>

// --- allocation ------------------------------------------------------------
void operator delete(void* aPtr)
	{
	if (aPtr)
		User::Free(aPtr);
	}

void operator delete[](void* aPtr)
	{
	if (aPtr)
		User::Free(aPtr);
	}

void operator delete(void* aPtr, TUint)
	{
	if (aPtr)
		User::Free(aPtr);
	}

// --- DLL thread-local storage ---------------------------------------------
TAny* Dll::Tls()
	{
	return UserSvr::DllTls(0);
	}

TInt Dll::SetTls(TAny* aPtr)
	{
	return UserSvr::DllSetTls(0, aPtr);
	}

// --- allocation, construction side -----------------------------------------
// e32base.h declares the plain allocator operators; only the deallocation side
// is a library symbol in this tree, so the matching definitions live here.  They
// allocate from the genuine EUSER heap.  A plain `new` (no TLeave) answers NULL
// on failure, which is what the non-leaving form is for.
TAny* operator new(TUint aSize)
	{
	return User::Alloc(aSize);
	}

TAny* operator new[](TUint aSize)
	{
	return User::Alloc(aSize);
	}
