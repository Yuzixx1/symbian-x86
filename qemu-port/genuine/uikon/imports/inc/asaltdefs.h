// asaltdefs.h -- PORT GLUE, not upstream source.
//
// Alarm Alert Server (ASALT) protocol defs: opcodes, response codes and the
// client/server state flags.  EIKSRV forwards alarm alerts to this server and
// EIKALSUP tracks its state; nothing of ASALT exists in the tree, so these are
// declarations only and every protocol message is a link stub.
#ifndef __ASALTDEFS_H_STUB__
#define __ASALTDEFS_H_STUB__

#include <e32std.h>

/** Alarm Alert Server response code. */
typedef TInt TASAltAlertServerResponse;

/** Alarm Alert Server response codes (ASALT). */
enum TASAltAlertServerResponseCode
	{
	EASAltAlertServerResponseNone = 0,
	EASAltAlertServerResponseClear,
	EASAltAlertServerResponseClearAll,
	EASAltAlertServerResponseQuietPeriod,
	EASAltAlertServerResponsePauseSound,
	EASAltAlertServerResponseSilence,
	EASAltAlertServerResponseSnooze,
	EASAltAlertServerResponseLast,
	};

/** Alarm Alert Server opcodes (ASALT), in protocol order. */
enum TASAltOpCode
	{
	EASAltOpCodeLogon = 0,
	EASAltOpCodeNotify,
	EASAltOpCodeNotifyCancel,
	EASAltOpCodeSetAlarm,
	EASAltOpCodeDeleteAlarm,
	EASAltOpCodeDeleteAlarmAll,
	EASAltOpCodeGetMaxAlarms,
	EASAltOpCodeSetState,
	EASAltOpCodeSetStateAll,
	EASAltOpCodeStartPlayingSound,
	EASAltOpCodeStopPlayingSound,
	EASAltOpCodeStopPlayingSoundAll,
	EASAltOpCodeVisible,
	EASAltOpCodeVisibleAll,
	EASAltOpCodeGetUserTime,
	EASAltOpCodeGetEndQuietTime,
	EASAltOpCodeSetDeferTime,
	EASAltOpCodeLast,
	};

/** State-flag indices of the alarm server (ASALT). */
enum TASAltStateFlags
	{
	EASAltStateFlagsInQuietPeriod = 0,
	EASAltStateFlagsSilentRunning,
	EASAltStateFlagsAlarmHasNoSoundFileName,
	EASAltStateFlagsLast,
	};

/** Alarm server state as seen by an ASALT client (ASALT). */
class TASAltClientServerStateFlags
	{
public:
	enum TFlags
		{
		EAlarmStateEnabled = 0x01,
		EAlarmStateQuiet = 0x02,
		};

	TASAltClientServerStateFlags();
	explicit TASAltClientServerStateFlags(TUint aFlags);

	TUint Value() const;
	TBool operator[](TInt aFlagIndex) const;
	void Set(TInt aFlagIndex);

private:
	TUint iFlags;
	};

/** ASALT protocol version, as returned by its server version query. */
const TInt KASAltVersionMajor = 1;
const TInt KASAltVersionMinor = 0;
const TInt KASAltVersionBuild = 0;

/** Longest alarm sound file name ASALT accepts. */
const TInt KMaxAlarmSoundNameLength = 128;

#endif // __ASALTDEFS_H_STUB__
