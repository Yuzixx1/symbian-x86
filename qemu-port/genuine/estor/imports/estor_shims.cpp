// estor_shims.cpp -- link shims for genuine/estor.
//
// Everything else the genuine store sources reference resolves either inside
// the image or as a PE2 import from EUSER/EFSRV.  The few exceptions:
//
// 1. operator delete / delete[] -- the store allocates non-CBase buffers
//    (HBufC8 clones, page arrays); CBase objects go through CBase::operator
//    delete (inline, User::Free).  The global operators are freestanding-pipe-
//    line glue: they forward to User::Free, which is what Symbian's runtime
//    does (EUSER's delete is not in the genuine bx86gcc def).
// 2. CPBEncryptParms::NewEncryptLC / NewDecryptLC / MaxCiphertextLength --
//    declared in the substitute pbedata.h because CPBEncryptParms derives from
//    CPBEncryptionBase and the UCRYPT sources construct it, but these three
//    implementations live in pbe.dll (weakcrypto), which this tree does not
//    carry.  An estor key object therefore cannot create a cipher; every path
//    leaves KErrNotSupported instead of silently returning NULL.
#include <e32std.h>
#include <pbedata.h>

void operator delete(void* aPtr) noexcept
	{ User::Free(aPtr); }
void operator delete[](void* aPtr) noexcept
	{ User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int) noexcept
	{ User::Free(aPtr); }

// pbe.dll shims: CPBEncryptParms is a serialisable CPBEncryptionBase, but the
// actual cipher objects are only creatable by pbe.dll.
CPBEncryptor* CPBEncryptParms::NewEncryptLC() const
	{ User::Leave(KErrNotSupported); return 0; }
CPBDecryptor* CPBEncryptParms::NewDecryptLC() const
	{ User::Leave(KErrNotSupported); return 0; }
TInt CPBEncryptParms::MaxCiphertextLength(TInt /*aPlaintextLength*/) const
	{ User::Leave(KErrNotSupported); return 0; }
