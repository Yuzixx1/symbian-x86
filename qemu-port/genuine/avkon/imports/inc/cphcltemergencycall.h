// cphcltemergencycall.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).
// The phone client (cphclt) emergency-call API is not in this workspace's
// package set; the surface below is what AknEcs.cpp (CAknEcsDetector) uses.
#ifndef __AK_CPHCLTEMERGENCYCALL_SUBSTITUTE_H__
#define __AK_CPHCLTEMERGENCYCALL_SUBSTITUTE_H__

#include <e32base.h>

class MPhCltEmergencyCallObserver
    {
public:
    virtual void HandleEmergencyDialL(const TInt aStatus) = 0;
protected:
    virtual ~MPhCltEmergencyCallObserver();
    };

class CPhCltEmergencyCall : public CBase
    {
public:
    IMPORT_C static CPhCltEmergencyCall* NewL(
        MPhCltEmergencyCallObserver* aObserver);
    IMPORT_C ~CPhCltEmergencyCall();
    IMPORT_C void DialEmergencyCallL(const TDesC& aNumber);
    IMPORT_C TBool FindEmergencyPhoneNumber(const TDesC& aNumber,
                                            TBool& aIsEmergency);
    IMPORT_C void CancelEmergencyCall();
    };

#endif // __AK_CPHCLTEMERGENCYCALL_SUBSTITUTE_H__
