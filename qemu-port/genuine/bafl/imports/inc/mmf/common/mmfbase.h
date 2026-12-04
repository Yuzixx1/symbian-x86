// mmfbase.h -- SUBSTITUTE for <mmf/common/mmfbase.h>, for the GENUINE BAFL.DLL
// build only (genuine/bafl/).  MMF is not in this source tree; BASSND.H uses
// exactly one thing from it: the TMdaPriorityPreference enum carried by
// TBaSoundPriorityBase::Set/PriorityPreference.  The values below are the
// SDK's TMdaPriorityPreference spelling; only the pass-through encoding of
// sound-priority settings depends on them, and no consumer of that encoding
// exists in this port yet.  If MMF is ever ported, delete this shim and point
// the casefold tree at the genuine header.
#ifndef __MMF_BASE_H_BAFL_STUB__
#define __MMF_BASE_H_BAFL_STUB__

#include <e32def.h>

enum TMdaPriorityPreference
	{
	EMdaPriorityPreferenceNone = 0,
	EMdaPriorityPreferenceTime = 100,
	EMdaPriorityPreferenceQuality = 200,
	EMdaPriorityPreferenceTimeAndQuality = 300,
	EMdaPriorityPreferenceNotification = 400,
	EMdaPriorityPreferenceUserChosen = 500,
	EMdaPriorityPreferenceStart = 1000,
	EMdaPriorityPreferenceEnd = 1999
	};

/** Priority bounds used by MMdaAudio* players; BASSND.CPP clamps against them. */
const TInt EMdaPriorityMin = -100;
const TInt EMdaPriorityMax = 100;

#endif
