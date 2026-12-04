// mdaaudiotoneplayer.h -- PORT GLUE, not upstream source (this chunk's copy).
//
// Media Server (MDA) audio clients.  The media server is not in this tree, so
// the utility classes UIKON/EIKSTD use to play tones are declared here and
// their bodies are link stubs (silent, no hardware).
// Differences from the shared uikon/imports copy: adds the tone-utility
// state enum, Volume() and PrepareToPlayDesSequence() used by
// eikkeysoundserver.cpp.
#ifndef __MDAAUDIOTONEPLAYER_H_STUB__
#define __MDAAUDIOTONEPLAYER_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Media Server priority values (MDA). */
enum TMdaPriorityPreference
	{
	EMdaPriorityPreferenceNone = 0,
	EMdaPriorityPreferenceTime,
	EMdaPriorityPreferenceQuality,
	EMdaPriorityPreferenceTimeAndQuality,
	};

/** Tone-utility states (MDA). */
enum TMdaAudioToneUtilityState
	{
	EMdaAudioToneUtilityNotPrepared = 0,
	EMdaAudioToneUtilityPrepared,
	EMdaAudioToneUtilityPlaying,
	EMdaAudioToneUtilityStoped,
	};

class CMdaServer;

/** Tone-playback completion callbacks (MDA). */
class MMdaAudioToneObserver
	{
public:
	virtual void MatoPrepareComplete(TInt aError) = 0;
	virtual void MatoPlayComplete(TInt aError) = 0;
	};

/** Plays tones and fixed sequences (MDA). */
class CMdaAudioToneUtility : public CBase
	{
public:
	IMPORT_C static CMdaAudioToneUtility* NewL(MMdaAudioToneObserver& aObserver,
	                                           CMdaServer* aServer = NULL);
	~CMdaAudioToneUtility();

	IMPORT_C void PrepareToPlayTone(TInt aFrequency,
	                                const TTimeIntervalMicroSeconds& aDuration);
	IMPORT_C void PrepareToPlayDesSequence(const TDesC8& aSequence);
	IMPORT_C void PrepareToPlayFixedSequence(TInt aSequenceNumber);
	IMPORT_C void PrepareToPlayFileSequenceL(const TDesC& aFileName);
	IMPORT_C void SetVolume(TInt aVolume);
	IMPORT_C TInt Volume();
	IMPORT_C TInt MaxVolume();
	IMPORT_C void SetPriority(TInt aPriority, TMdaPriorityPreference aPref);
	IMPORT_C void SetRepeats(TInt aRepeatNumberOfTimes,
	                         const TTimeIntervalMicroSeconds& aTrailingSilence);
	IMPORT_C void Play();
	IMPORT_C void CancelPlay();
	IMPORT_C void Stop();
	IMPORT_C TInt State();
	IMPORT_C const TTimeIntervalMicroSeconds& Duration();
	IMPORT_C void SetDTMFLengths(const TTimeIntervalMicroSeconds32& aToneOnLength,
	                             const TTimeIntervalMicroSeconds32& aToneOffLength,
	                             const TTimeIntervalMicroSeconds32& aPauseLength);

private:
	TInt iReserved[8];
	};

#endif // __MDAAUDIOTONEPLAYER_H_STUB__
