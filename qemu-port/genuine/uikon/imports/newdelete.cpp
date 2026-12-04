// Port glue for the genuine UIKON images: C++ global allocation operators.
//
// GCC emits _Znwj / _Znaj / _ZdlPvj / _ZdaPv, which no genuine EABI def names.
// Until now build_uikon.py turned each into a zero-return absent-library stub,
// so CCoeControl::Constructor -> RCoeDynamicDataStorage::ReserveL wrote
// through a NULL pointer and the app died with a #GP before any chrome.
// Route every allocation through the genuine EUSER heap API, the same bridge
// the BCTESTPANE builder already uses for its own operator delete.

#include <e32std.h>

void* operator new(unsigned int aSize) throw()
    {
    return (void*)User::Alloc(aSize);
    }

void* operator new[](unsigned int aSize) throw()
    {
    return (void*)User::Alloc(aSize);
    }

void operator delete(void* aPtr) throw()
    {
    User::Free(aPtr);
    }

void operator delete[](void* aPtr) throw()
    {
    User::Free(aPtr);
    }

void operator delete(void* aPtr, unsigned int) throw()
    {
    User::Free(aPtr);
    }
