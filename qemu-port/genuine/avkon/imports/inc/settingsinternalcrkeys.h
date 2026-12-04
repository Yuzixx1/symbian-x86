// settingsinternalcrkeys.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).
// Settings-internal Central Repository keys are not exported by this
// workspace; the keys AvKon reads are declared with their genuine names.
// The UID/key values are placeholders: repository reads resolve to
// KErrNotFound in the stubs.
#ifndef __AK_SETTINGSINTERNALCRKEYS_SUBSTITUTE_H__
#define __AK_SETTINGSINTERNALCRKEYS_SUBSTITUTE_H__
#include <centralrepository.h>
const TUid KCRUidPersonalisation = { 0x101F876F };
// Security-settings Central Repository UID: Nokia-internal, not in this
// workspace; placeholder value (repository reads resolve to KErrNotFound
// in the port stubs, which every caller treats as "not locked").
const TUid KCRUidSecuritySettings = { 0x102824A5 };
const TUint32 KSettingsAutolockStatus = 0x00000001;
const TUint32 KSettingsOriButtonEnabled = 0x00000002;
#endif
