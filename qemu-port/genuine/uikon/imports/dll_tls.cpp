// Port glue: genuine per-DLL TLS for the UIKON images.
//
// build_uikon.py used to turn Dll::Tls/SetTls/FreeTls into zero-return link
// stubs.  CCoeEnv::Static(TUid) then passed a bogus this to FindStatic and
// BCTESTPANE faulted in TDblQueIterBase.  Route these through the genuine
// EUSER UserSvr TLS API.
//
// The key has to be PER-IMAGE.  Genuine Dll::Tls keys the thread's slot on
// MODULE_HANDLE (kernelhwsrv/kernel/eka/euser/epoc/up_dll_tls.cpp ->
// TLocalThreadData::DllTls, keyed on STls::iHandle), so two images can never
// share one slot on hardware.  A statically-linked PE2 image in this port has
// no module handle to hand them, so the image's own UID3 stands in -- the
// same recipe as genuine/gdi/imports/port_shims.cpp (FBSCLI), genuine/wserv,
// genuine/fbs and genuine/featmgr.  build_uikon.py compiles this file once
// per image and passes that image's UID3 as UIKON_TLS_IMAGE_KEY.  The one
// shared value this file used to carry (CONE.DLL's 0x10003A41) gave all four
// UIKON images -- CONE 0x10003A41, EIKCORE 0x10004892, EIKSRV 0x10003A4A,
// EIKSRVC 0x100053B1 -- the SAME per-thread slot, so any non-CONE Dll::Tls
// writer compiled into another UIKON image replaced TheCoe with its own
// pointer: CEikApplication's constructor-captured iCoeEnv then disagreed
// with CCoeEnv::Static() (EIKAPP marker mismatch) and CCoeEnv::iFsSession
// reached the file server as handle 0 (KERN-EXEC 0 in EFsFileOpen).
//
// Distinct against the other UserSvr-keyed port images: ECOM (0), FBSCLI
// (0x10003A15), FBSERV (0x10003A16), WS32 (0x10003B21), FEATMGR (0x10005A2B).

#include <e32std.h>
#include <e32svr.h>

#ifndef UIKON_TLS_IMAGE_KEY
#define UIKON_TLS_IMAGE_KEY 0x10003A41   // CONE.DLL UID3 (legacy shared value)
#endif

static const TInt KUiKonTlsKey = (TInt)(UIKON_TLS_IMAGE_KEY);

TAny* Dll::Tls()
    {
    return UserSvr::DllTls(KUiKonTlsKey);
    }

TInt Dll::SetTls(TAny* aPtr)
    {
    return UserSvr::DllSetTls(KUiKonTlsKey, aPtr);
    }

void Dll::FreeTls()
    {
    UserSvr::DllFreeTls(KUiKonTlsKey);
    }
