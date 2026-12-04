// startupdomainpskeys.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  The
// Startup domain's publish-and-subscribe keys are not exported by this
// workspace; the keys AvKon reads are declared with their genuine names.
// Values are placeholders: RProperty::Get returns the default in the stubs.
#ifndef __AK_STARTUPDOMAINPSKEYS_SUBSTITUTE_H__
#define __AK_STARTUPDOMAINPSKEYS_SUBSTITUTE_H__
#include <e32std.h>
const TUid KPSUidStartup = { 0x101F8765 };
enum TPSStartupUiPhase
    {
    EStartupUiPhaseNone = 0,
    EStartupUiPhaseStartup,
    EStartupUiPhaseShutdown,
    EStartupUiPhaseAllDone,
    };
const TUint32 KPSStartupUiPhase = 0x00000001;
#endif
