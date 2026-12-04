// hwrmlight.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  HWRM is not in
// this workspace's package set; the surface below is what the genuine AvKon
// sources use (CAknSkinnableClock, aknstatuspanedigitalclock).
#ifndef __AK_HWRMLIGHT_SUBSTITUTE_H__
#define __AK_HWRMLIGHT_SUBSTITUTE_H__

#include <e32base.h>

class MHWRMLightObserver;

class CHWRMLight : public CBase
    {
public:
    enum TLightTarget
        {
        EPrimaryDisplay = 0,
        ESecondaryDisplay,
        EPrimaryDisplayAndKeyboard,
        };
    enum TLightStatus
        {
        ELightOff = 0,
        ELightOn,
        ELightBlink,
        };
    IMPORT_C static CHWRMLight* NewL(MHWRMLightObserver* aObserver);
    IMPORT_C static CHWRMLight* NewLC(MHWRMLightObserver* aObserver);
    IMPORT_C ~CHWRMLight();
    IMPORT_C void LightOnL(TInt aTarget);
    IMPORT_C void LightOffL(TInt aTarget);
    IMPORT_C void ReserveLightL(TInt aTarget);
    IMPORT_C void ReleaseLight(TInt aTarget);
    };

class MHWRMLightObserver
    {
public:
    virtual void LightStatusChanged(TInt aTarget,
                                    CHWRMLight::TLightStatus aStatus) = 0;
protected:
    virtual ~MHWRMLightObserver();
    };

#endif // __AK_HWRMLIGHT_SUBSTITUTE_H__
