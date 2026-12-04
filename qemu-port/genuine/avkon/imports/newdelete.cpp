// Port glue for the genuine AVKON image: C++ global allocation operators.
//
// GCC emits _Znaj / _ZdaPv / _ZdlPvj, which no genuine EABI def names, so
// build_avkon.py's stub pass turned each into a zero-return absent-library
// stub (obj/avkon_stubs.json listed _Znaj).  The sibling EIKCOCTL stub of
// _Znwj measured as a user-mode NULL deref (boot ph18f, CEikScrollBarFrame::
// SetParentWindow, eip=0x016fefb6 cr2=0); avkon's _Znaj is the same
// zero-return family on the array-allocation path, so the next `new T[]`
// inside avkon code would fault identically mid UI construction.
//
// Same fix as the UIKON precedent (genuine/uikon/imports/newdelete.cpp):
// route every allocation through the genuine EUSER heap API (euseru.def
// bx86gcc ordinals 646 User::Alloc / 644 User::Free).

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
