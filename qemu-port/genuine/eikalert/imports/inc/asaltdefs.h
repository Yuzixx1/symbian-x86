// asaltdefs.h -- PORT GLUE, not upstream source (this chunk's copy).
//
// Alarm Alert Server (ASALT) protocol defs: opcodes, response codes and the
// client/server state flags.  Nothing of ASALT exists in the tree, so these
// are declarations only and every protocol message is a link stub.
// Differences from the shared uikon/imports copy: this version INCLUDES the
// genuine <asshddefs.h> (EIKALSRV.H pulls both, and the shared copy's
// KMaxAlarmSoundNameLength duplicate-definition clashed with the genuine
// ASShdDefs.h value) and defines none of the KMax* alarm-name constants.
#ifndef __ASALTDEFS_H_STUB__
#define __ASALTDEFS_H_STUB__

#include <e32std.h>
#include <asshddefs.h>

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

#endif // __ASALTDEFS_H_STUB__
