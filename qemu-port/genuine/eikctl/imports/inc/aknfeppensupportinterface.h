// aknfeppensupportinterface.h -- PORT SUBSTITUTE (genuine/eikctl/imports/inc).
// The pen-input support interface belongs to the FEP layer, absent from this
// workspace; CAknTouchPane stores and calls this interface.  Bodies are link
// stubs; no FEP is installed in this port.
#ifndef __AK_EIKCTL_AKNFEPPENSUPPORTINTERFACE_H__
#define __AK_EIKCTL_AKNFEPPENSUPPORTINTERFACE_H__

#include <e32std.h>

class MAknFepPenSupportInterface
    {
public:
    virtual void ActivatePenInputL() = 0;
    virtual void DeactivatePenInputL() = 0;
    };

#endif // __AK_EIKCTL_AKNFEPPENSUPPORTINTERFACE_H__
