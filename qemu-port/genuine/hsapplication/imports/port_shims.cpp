// port_shims.cpp -- x86/PC port glue for the genuine hsapplication build.
// Same shape as genuine/homescreen/imports/port_shims.cpp:
//  1. operator new/delete over a static arena: the port kernel installs no
//     RAllocator on user threads and the staged genuine EUSER.DLL exports no
//     operator new/delete, so the genuine sources' new(ELeave) needs one.
//  2. E32MissingExportTrap: the image is an EXE with no exports; this trap
//     exists only for symmetry with the other genuine chunks.

static char   sArena[256 * 1024];
static unsigned sArenaUsed = 0;

void* operator new(unsigned int aSize)
    {
    unsigned n = (aSize + 7u) & ~7u;
    if (!n || sArenaUsed + n > sizeof(sArena))
        return 0;
    void* p = &sArena[sArenaUsed];
    sArenaUsed += n;
    return p;
    }

void* operator new[](unsigned int aSize) { return operator new(aSize); }
void operator delete(void* aPtr) { (void)aPtr; }
void operator delete[](void* aPtr) { (void)aPtr; }
void operator delete(void* aPtr, unsigned int) { (void)aPtr; }
void operator delete[](void* aPtr, unsigned int) { (void)aPtr; }

extern "C" void E32MissingExportTrap(TInt aOrdinal)
    {
    _LIT(KE32MissingExportCategory, "E32MissingExport");
    User::Panic(KE32MissingExportCategory, aOrdinal);
    }

// freestanding abort(): the genuine main.cpp's QtFatalMsg branch.  A fatal
// user panic is the fail-closed behaviour (nothing continues silently).
extern "C" void abort(void)
    {
    _LIT(KAbortCategory, "hsapplication");
    User::Panic(KAbortCategory, 1);
    }

// Fail-closed unwinder stand-ins.  main.cpp's try/catch compiles with
// -fexceptions, but no code in this image can actually throw (the Qt/Hb
// surface is fail-closed no-ops), so these exist to satisfy the link only.
// A throw would terminate: the personality never installs a handler and
// _Unwind_Resume panics via abort() above.
struct _Unwind_Exception;

extern "C" int __gxx_personality_v0(int /*version*/, int /*actions*/,
        unsigned long long /*exceptionClass*/,
        _Unwind_Exception* /*exceptionObject*/, void* /*context*/)
    {
    return 8;   // _URC_CONTINUE_UNWIND: no handler is ever installed
    }

extern "C" void _Unwind_Resume(_Unwind_Exception*)
    {
    abort();
    }
