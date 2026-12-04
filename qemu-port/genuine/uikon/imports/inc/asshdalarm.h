// asshdalarm.h -- PORT GLUE, not upstream source.
//
// Alarm Server (ASSHD) client definitions.  The alarm server is not in this tree,
// but the genuine UIKON server (EIKSRV) proxies alarm activity to it and the
// shutdown/alarm support classes (EIKALSRV/EIKALSUP) are its clients.
// Declarations only; bodies are link stubs, so no alarm is ever created.
#ifndef __ASSHDALARM_H_STUB__
#define __ASSHDALARM_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Identifier of an alarm in the alarm server (ASSHD). */
class TAlarmId
	{
public:
	TAlarmId();
	TAlarmId(TUint32 aId);

	TUint32 Value() const;
	TBool operator==(const TAlarmId& aId) const;
	TBool operator!=(const TAlarmId& aId) const;
	TAlarmId& operator=(TUint32 aId);

private:
	TUint32 iId;
	};

const TAlarmId KNullAlarmId;

/** One alarm as held by the alarm server (ASSHD). */
class TASShdAlarm
	{
public:
	enum TAlarmCharacter
		{
		EAlarmCharacterAny = 0,
		};

	TASShdAlarm();

	TAlarmId Id() const;
	void SetId(TAlarmId aId);

	TTime NextDueTime() const;
	void SetNextDueTime(const TTime& aTime);
	TTime OriginalExpiryTime() const;
	void SetOriginalExpiryTime(const TTime& aTime);

	TBool IsFloating() const;
	void SetFloating(TBool aFloating);
	TBool HasAssociatedData() const;
	void SetData(const TDesC8& aData);
	const TDesC8& Data() const;

	void SetUtcStateL(TBool aUtc, const TTime& aTime);
	TTime UtcNextDueTime() const;

	void ExternalizeL(RWriteStream& aStream) const;
	void InternalizeL(RReadStream& aStream);

private:
	TInt iReserved[16];
	};

/** Alarm-server name / version identity. */
_LIT(KAlarmAlertServerName, "AlarmAlertServer");
_LIT(KAlarmServerImageName, "alarmserver");
const TVersion KAlarmAlertServerVersion(1, 0, 0);

const TInt KAlarmDefaultSnoozeInMinutes = 5;
const TInt KAlarmMaxAlarms = 16;

#endif // __ASSHDALARM_H_STUB__
