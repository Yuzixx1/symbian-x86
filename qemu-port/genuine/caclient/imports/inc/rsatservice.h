/* rsatservice.h -- PORT SUBSTITUTE for the absent SatClient service
 * interface.  All calls leave with KErrNotSupported: the SIM icon path of
 * the genuine camenuiconutility compiles but never reports an icon. */
#ifndef __CACLIENT_SHIM_RSATSERVICE_H__
#define __CACLIENT_SHIM_RSATSERVICE_H__
#include <e32std.h>
#include <rsatsession.h>

class RSatService
    {
public:
    void OpenL(RSatSession&) { User::Leave(KErrNotSupported); }
    void GetIconInfoL(TUint8, RIconEf&) { User::Leave(KErrNotSupported); }
    CFbsBitmap* GetIconL(const TSatIconId&)
        { User::Leave(KErrNotSupported); return 0; }
    void Close() {}
    };
#endif // __CACLIENT_SHIM_RSATSERVICE_H__
