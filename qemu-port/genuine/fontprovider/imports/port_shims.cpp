// port_shims.cpp -- x86/PC port glue for the genuine FONTPROVIDER build.
// PORT GLUE, not Symbian source.  The genuine EUSER.DLL in this workspace
// exports no C++ operator new/delete (kernelhwsrv/kernel/eka/bx86gcc/
// euseru.def has no _Znwj/_ZdlPvj entry), and there is no C++ runtime here
// (freestanding images, no libstdc++).  g++ emits `operator new(unsigned
// int)` for FontProvider.cpp's non-CBase allocations (`new TTypefaceSupport`
// in ChineseLinkedFontPresent) and the freeing/sized deletes that pair with
// them.  Both forward to the genuine EUSER heap: User::Alloc (ordinal 646)
// / User::Free (ordinal 644), exactly the recipe
// genuine/wserv/imports/port_shims.cpp and
// genuine/featmgr/imports/port_shims.cpp use.
#include <e32std.h>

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

void operator delete(void* aPtr)
    {
    if (aPtr)
        User::Free(aPtr);
    }

void operator delete(void* aPtr, unsigned int)
    {
    if (aPtr)
        User::Free(aPtr);
    }

void operator delete[](void* aPtr)
    {
    if (aPtr)
        User::Free(aPtr);
    }

void operator delete[](void* aPtr, unsigned int)
    {
    if (aPtr)
        User::Free(aPtr);
    }
