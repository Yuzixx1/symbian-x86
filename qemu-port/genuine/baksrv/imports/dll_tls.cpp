// dll_tls.cpp -- port glue: genuine per-DLL TLS for BAKSRV.DLL.
// PORT GLUE, not Symbian source.  Same shape as genuine/uikon/imports/
// dll_tls.cpp (see that file's notes) and the same recipe as genuine/gdi,
// genuine/wserv, genuine/fbs and genuine/featmgr.
//
// bsul's clientmessage.cpp keys its per-thread CClientMessage framework state
// on Dll::Tls/SetTls.  Genuine EUSER keys the thread slot on MODULE_HANDLE
// (kernelhwsrv/kernel/eka/euser/epoc/up_dll_tls.cpp -> TLocalThreadData::
// DllTls, keyed on STls::iHandle); a statically-linked PE2 image in this port
// has no module handle to hand it, so this image's own UID3 stands in --
// BAKSRV.DLL's 0x10004901, distinct from every other port image's key
// (FEATMGR 0x10005A2B, CONE 0x10003A41, EIKSRV 0x10003A4A, ...).
#include <e32std.h>
#include <e32svr.h>

static const TInt KBakSrvTlsKey = (TInt)(0x10004901);

TAny* Dll::Tls()
    {
    return UserSvr::DllTls(KBakSrvTlsKey);
    }

TInt Dll::SetTls(TAny* aPtr)
    {
    return UserSvr::DllSetTls(KBakSrvTlsKey, aPtr);
    }

void Dll::FreeTls()
    {
    UserSvr::DllFreeTls(KBakSrvTlsKey);
    }
