// ctsy/serviceapi/ctsydomainpskeys.h -- PORT SUBSTITUTE
// (genuine/avkon/imports/inc).  The Telephony Server (CTSY) publish-and-
// subscribe keys are not exported by this workspace (the s60compatibility-
// headers copy is a stub that re-includes this path).  The keys AvKon reads
// are declared with their genuine names; values are placeholders: RProperty::
// Get returns the default in the port stubs.
#ifndef __AK_CTSYDOMAINPSKEYS_SUBSTITUTE_H__
#define __AK_CTSYDOMAINPSKEYS_SUBSTITUTE_H__
#include <e32std.h>
const TUid KPSUidCtsyCallInformation = { 0x101F8782 };
const TUint32 KCTsyCallState = 0x00000001;
enum TPSCTsyCallState
    {
    EPSCTsyCallStateUninitialized = 0,
    EPSCTsyCallStateDialling,
    EPSCTsyCallStateRinging,
    EPSCTsyCallStateAnswering,
    EPSCTsyCallStateConnecting,
    EPSCTsyCallStateConnected,
    EPSCTsyCallStateHangupLocal,
    EPSCTsyCallStateHangupRemote,
    EPSCTsyCallStateDropped,
    EPSCTsyCallStateHold,
    EPSCTsyCallStateTransferring,
    EPSCTsyCallStateTransferConnected,
    EPSCTsyCallStateSwapping,
    };
const TUid KPSUidCtsyEmergencyCallInfo = { 0x101F8783 };
const TUint32 KCTSYEmergencyCallInfo = 0x00000001;
#endif
