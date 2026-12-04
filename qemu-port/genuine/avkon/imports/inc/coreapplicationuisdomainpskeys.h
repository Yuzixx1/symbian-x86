// coreapplicationuisdomainpskeys.h -- PORT SUBSTITUTE
// (genuine/avkon/imports/inc).  The Core Application UIs' publish-and-subscribe
// keys are not exported by this workspace; the keys AvKon reads are declared
// with their genuine names.  Values are placeholders: RProperty::Get returns
// the default/zero in the stubs.
#ifndef __AK_COREAPPLICATIONUISDOMAINPSKEYS_SUBSTITUTE_H__
#define __AK_COREAPPLICATIONUISDOMAINPSKEYS_SUBSTITUTE_H__
#include <e32std.h>
#include <e32property.h>
const TUid KPSUidCoreApplicationUIs = { 0x101F8768 };
enum TCoreAppUIsAutolockStatusValues
    {
    EAutolockOff = 0,
    EAutolockOn,
    };
const TUint32 KCoreAppUIsAutolockStatus = 0x00000001;
const TUint32 KCoreAppUIsMtvRecStatus = 0x00000002;
#endif
