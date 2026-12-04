// devicelockaccessapi.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  The
// DevLock client API is not in this workspace's package set; the surface
// below is what AknKeyLock.cpp uses.
#ifndef __AK_DEVICELOCKACCESSAPI_SUBSTITUTE_H__
#define __AK_DEVICELOCKACCESSAPI_SUBSTITUTE_H__
#include <e32base.h>
class CDevicelockAccessApi : public CBase
    {
public:
    IMPORT_C static CDevicelockAccessApi* NewL();
    IMPORT_C ~CDevicelockAccessApi();
    IMPORT_C TBool IsDevicelockEnabled() const;
    IMPORT_C void OfferDevicelock();
    };
#endif
