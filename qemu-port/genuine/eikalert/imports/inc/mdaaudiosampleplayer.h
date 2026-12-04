// mdaudiosampleplayer.h -- PORT GLUE, not upstream source (this chunk's copy).
//
// Media Server (MDA) sample/file player plus the CMdaServer session handle.
// Declarations only; bodies are link stubs (nothing is played).
// Differences from the shared uikon/imports copy: adds
// NewDesPlayerReadOnlyL() used by eikkeysoundserver.cpp.
#ifndef __MDAAUDIOSAMPLEPLAYER_H_STUB__
#define __MDAAUDIOSAMPLEPLAYER_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <mdaaudiotoneplayer.h>

/** Media Server session (MDA). */
class CMdaServer : public CBase
	{
public:
	IMPORT_C static CMdaServer* NewL();
	~CMdaServer();
	};

/** File/sample-player callbacks (MDA). */
class MMdaAudioPlayerCallback
	{
public:
	virtual void MapcInitComplete(TInt aError,
	                              const TTimeIntervalMicroSeconds& aDuration) = 0;
	virtual void MapcPlayComplete(TInt aError) = 0;
	};

/** Plays audio files and descriptors (MDA). */
class CMdaAudioPlayerUtility : public CBase
	{
public:
	IMPORT_C static CMdaAudioPlayerUtility* NewFilePlayerL(
			const TDesC& aFileName, MMdaAudioPlayerCallback& aCallback,
			TInt aPriority = 0,
			TMdaPriorityPreference aPref = EMdaPriorityPreferenceNone,
			CMdaServer* aServer = NULL);
	IMPORT_C static CMdaAudioPlayerUtility* NewDesPlayerL(
			const TDesC8& aData, MMdaAudioPlayerCallback& aCallback,
			TInt aPriority = 0,
			TMdaPriorityPreference aPref = EMdaPriorityPreferenceNone,
			CMdaServer* aServer = NULL);
	IMPORT_C static CMdaAudioPlayerUtility* NewDesPlayerReadOnlyL(
			const TDesC8& aData, MMdaAudioPlayerCallback& aCallback,
			TInt aPriority = 0,
			TMdaPriorityPreference aPref = EMdaPriorityPreferenceNone,
			CMdaServer* aServer = NULL);
	~CMdaAudioPlayerUtility();

	IMPORT_C void OpenFileL(const TDesC& aFileName);
	IMPORT_C void OpenDesL(const TDesC8& aData);
	IMPORT_C void SetVolume(TInt aVolume);
	IMPORT_C TInt Volume();
	IMPORT_C TInt MaxVolume();
	IMPORT_C void SetPriority(TInt aPriority, TMdaPriorityPreference aPref);
	IMPORT_C void SetRepeats(TInt aRepeatNumberOfTimes,
	                         const TTimeIntervalMicroSeconds& aTrailingSilence);
	IMPORT_C void Play();
	IMPORT_C void Stop();
	IMPORT_C void Close();
	IMPORT_C TInt State();
	IMPORT_C const TTimeIntervalMicroSeconds& Duration();
	IMPORT_C TInt GetPosition(TTimeIntervalMicroSeconds& aPosition);
	IMPORT_C void SetPosition(const TTimeIntervalMicroSeconds& aPosition);

private:
	TInt iReserved[8];
	};

#endif // __MDAAUDIOSAMPLEPLAYER_H_STUB__
