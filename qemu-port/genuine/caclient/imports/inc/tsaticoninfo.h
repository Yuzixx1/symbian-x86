/* tsaticoninfo.h -- PORT SUBSTITUTE for the absent SatClient icon-info
 * types (the .pro's ../extinc include tree is not in this workspace). */
#ifndef __CACLIENT_SHIM_TSATICONINFO_H__
#define __CACLIENT_SHIM_TSATICONINFO_H__
#include <e32std.h>

struct TSatIconId
    {
    TSize IconSize() const { return TSize(0, 0); }
    TInt IconId() const { return 0; }
    };

class RIconEf
    {
public:
    TInt Count() const { return 0; }
    const TSatIconId& operator[](TInt) const { static TSatIconId s; return s; }
    void Close() {}
    };
#endif // __CACLIENT_SHIM_TSATICONINFO_H__
