/* rsatsession.h -- PORT SUBSTITUTE.  SatClient (RSatSession) is genuinely
 * absent from this workspace: the .pro's ../extinc include tree does not
 * exist here, so the SIM icon path of the genuine camenuiconutility
 * compiles against these fail-closed substitutes and its calls leave with
 * KErrNotSupported.  No SIM behaviour is invented. */
#ifndef __CACLIENT_SHIM_RSATSESSION_H__
#define __CACLIENT_SHIM_RSATSESSION_H__
#include <e32std.h>

class RSatSession
    {
public:
    TInt ConnectL() { User::Leave(KErrNotSupported); return KErrNone; }
    void Close() {}
    };
#endif // __CACLIENT_SHIM_RSATSESSION_H__
