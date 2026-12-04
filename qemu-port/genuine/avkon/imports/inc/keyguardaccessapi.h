// keyguardaccessapi.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  The
// keyguard client API is not in this workspace's package set; AvKon's use is
// CKeyguardAccessApi::IsKeyguardEnabled() in AknKeyLock.cpp.
#ifndef __AK_KEYGUARDACCESSAPI_SUBSTITUTE_H__
#define __AK_KEYGUARDACCESSAPI_SUBSTITUTE_H__
#include <e32base.h>
class CKeyguardAccessApi : public CBase
    {
public:
    IMPORT_C static CKeyguardAccessApi* NewL();
    IMPORT_C ~CKeyguardAccessApi();
    IMPORT_C TBool IsKeyguardEnabled() const;
    IMPORT_C void EnableKeyguard(TBool aSendEvent);
    IMPORT_C void OfferKeyguard();
    IMPORT_C void DisableKeyguard(TBool aSendEvent);
    };
#endif
