// Port glue for the genuine EIKCTL/EIKCOCTL images: C++ global allocation
// operators.
//
// GCC emits _Znwj / _Znaj / _ZdlPvj / _ZdaPv, which no genuine EABI def names,
// so build_eikctl.py's stub pass turned each into a zero-return absent-library
// stub (obj/eikcoctl_stubs.json listed _Znwj, obj/eikctl_stubs.json _ZdaPv).
// Measured consequence (boot ph18f, pid 27 EikAppUiServerThread):
// CEikCba::CreateScrollBarFrameL -> CEikScrollBarFrame::SetParentWindow hit
// the iExtension==NULL branch, called the stubbed `operator new(32)`, got 0
// back and stored through it -> user-mode NULL deref at eip=0x016fefb6
// (cr2=0), killing the thread before !EikAppUiServer published.
//
// Same fix as the UIKON precedent (genuine/uikon/imports/newdelete.cpp, whose
// comment records the identical measured failure in CONE): route every
// allocation through the genuine EUSER heap API (euseru.def bx86gcc ordinals
// 646 User::Alloc / 644 User::Free).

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
