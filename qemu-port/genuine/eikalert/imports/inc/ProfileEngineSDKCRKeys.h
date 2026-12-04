// ProfileEngineSDKCRKeys.h -- PORT GLUE, not upstream source.
//
// The Profile Engine SDK central-repository keys are not part of this
// workspace's package set, but eikkeysoundserver.cpp reads the active
// keypad volume from the profile engine repository.  CRepository is
// genuine; these are the standard published profile-engine repository UID
// and active-keypad-volume key.
#ifndef __PROFILEENGINESDKCRKEYS_H_STUB__
#define __PROFILEENGINESDKCRKEYS_H_STUB__

#include <e32std.h>

/** Profile Engine central repository UID. */
const TUid KCRUidProfileEngine = {0x101F8769};

/** Profile Engine: active profile keypad volume key. */
const TUint32 KProEngActiveKeypadVolume = 0x0000000A;

/** Profile Engine: active profile warning tones key. */
const TUint32 KProEngActiveWarningTones = 0x0000000B;

#endif
