// bassnd.h -- PORT GLUE, not upstream source.
//
// BAFL system-sound lookup.  CEikonEnv's sound player (CONE coesndpy.cpp) asks
// BAFL which file/tone/sequence to play for a system sound type; the tree has
// no BAFL, so the types are declared here and the lookup body is a link stub
// that answers KErrNotSupported (no sound is played).
#ifndef __BASSND_H_STUB__
#define __BASSND_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <f32file.h>

/** Name of a system sound resource. */
typedef TBuf<256> TBaSystemSoundName;

/** Selects a system sound: a sound class plus an optional specific sound. */
class TBaSystemSoundType
	{
public:
	TBaSystemSoundType();
	TBaSystemSoundType(TUint32 aMajor, TUid aMinor);

	TBool operator==(const TBaSystemSoundType& aType) const;
	TBool operator!=(const TBaSystemSoundType& aType) const;

public:
	TUint32 iMajor;
	TUid iMinor;
	};

/** Resolved description of a system sound (BAFL). */
class TBaSystemSoundInfo
	{
public:
	enum TSoundCategory
		{
		ENone = 0,
		EFile,
		ETone,
		ESequence,
		};

	/** A tone: frequency in Hz plus duration. */
	class TTone
		{
	public:
		TInt iFrequency;
		// TTimeIntervalMicroSeconds32 (not ...MicroSeconds): the genuine
		// e32std.h in kernelhwsrv/ only gives the 64-bit interval Int64(),
		// while the genuine CONE source calls .Int() on this member.
		TTimeIntervalMicroSeconds32 iDuration;
		};

	TBaSystemSoundInfo();

	TSoundCategory SoundCategory() const;
	TBaSystemSoundName FileName() const;
	TInt FixedSequenceNumber() const;
	TTone Tone() const;

public:
	// Members the genuine CONE sound player touches directly.
	TBaSystemSoundType iType;
	TInt iPriority;
	TInt iVolume;

private:
	TSoundCategory iCategory;
	TBaSystemSoundName iFileName;
	TInt iFixedSequenceNumber;
	TTone iTone;
	};

/** BAFL system-sound lookup. */
class BaSystemSound
	{
public:
	IMPORT_C static TInt GetSound(RFs& aFs, const TBaSystemSoundType& aType,
	                              TBaSystemSoundInfo& aInfo);
	};

#endif // __BASSND_H_STUB__
