// port_shims.cpp -- x86/PC port glue for the genuine CDLENGINE build.
// PORT GLUE, not Symbian source.  Same shape as the akngraphics chunk's
// imports/port_shims.cpp (arena new/delete, E32MissingExportTrap), with one
// addition this image needs:
//
// Dll::Tls / Dll::SetTls / Dll::FreeTls.  EUSER exports the mechanism
// (UserSvr::DllTls / UserSvr::DllSetTls / UserSvr::DllFreeTls, keyed
// (handle, dll-uid) per thread -- kernelhwsrv euser/epoc/arm/uc_data.cpp
// TLocalThreadData::DllTls), but the genuine Dll::Tls entry needs the module
// handle the loader passes, and this port's loader passes none (see
// genuine/ecom/imports/port_shims.cpp, which hardcodes slot 0 for its images).
// The CDL engine IS a Dll::Tls user by design: CCdlEngineBase stores itself in
// its DLL's TLS (CCdlEngine.cpp Static()/ctor/dtor) and every CDL client finds
// the engine there.  Slot 0 in this port is already taken in the app thread by
// the aknicon TLS singleton stub path, so this image addresses the genuine TLS
// array with its own handle instead: KCdlTlsHandle below, unique to this
// image.  Same genuine EUSER mechanism, same per-thread keying, just a handle
// this port assigns rather than the loader.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>

static char   sArena[1024 * 1024];
static unsigned sArenaUsed = 0;

static void* ArenaAlloc(unsigned aSize)
    {
    unsigned n = (aSize + 7u) & ~7u;
    if (!n || sArenaUsed + n > sizeof(sArena))
        return 0;
    void* p = &sArena[sArenaUsed];
    sArenaUsed += n;
    return p;
    }

void* operator new(unsigned int aSize)              { return ArenaAlloc(aSize); }
void* operator new[](unsigned int aSize)            { return ArenaAlloc(aSize); }
void operator delete(void*)                         { }
void operator delete(void*, unsigned int)           { }
void operator delete[](void*)                       { }
void operator delete[](void*, unsigned int)         { }

// E32MissingExportTrap is the target of the generated trap stubs for genuine
// export slots this tree cannot implement; it panics with the ordinal asked for.
_LIT(KE32MissingExportCategory,"E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
    {
    User::Panic(KE32MissingExportCategory,aOrdinal);
    }

// The CDL engine's own TLS handle (see the header comment).  0x101f8243 is the
// CDL engine image's own uid3 (CdlEngine.mmp), so the key is stable and unique
// to this image.
const TInt KCdlTlsHandle = 0x101f8243;

TAny* Dll::Tls()
    {
    return UserSvr::DllTls(KCdlTlsHandle);
    }

TInt Dll::SetTls(TAny* aPtr)
    {
    return UserSvr::DllSetTls(KCdlTlsHandle, aPtr);
    }

void Dll::FreeTls()
    {
    UserSvr::DllFreeTls(KCdlTlsHandle);
    }
