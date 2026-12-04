// s32ucmp.h -- substitute for the SDK stream unicode-conversion header.
// PORT GLUE, not upstream source.
//
// APGICNFL.CPP includes it for TUnicodeCompressor/TMemoryUnicodeSource, which
// back CApaResourceFileWriterBase::AsCompressedUnicodeLC.  That helper has no
// caller anywhere in this workspace, and implementing Symbian's SCU (Standard
// Compression Scheme for Unicode) here would be a re-derivation of a whole
// component -- so the compressor reports KErrNotSupported instead of emitting
// bytes that would not be the genuine compressed-unicode format.  Any symbol
// the genuine sources actually call surfaces at link time as a stub and gets
// an honest body.
#ifndef __S32UCMP_H_STUB__
#define __S32UCMP_H_STUB__

#include <s32strm.h>

class TMemoryUnicodeSource
	{
public:
	IMPORT_C TMemoryUnicodeSource(const TUint16* aPtr);
private:
	friend class TUnicodeCompressor;
	const TUint16* iPtr;
	};

class TUnicodeCompressor
	{
public:
	IMPORT_C static TInt CompressedSizeL(TMemoryUnicodeSource& aSource,
                                         TInt aNumberOfSourceElements);
	IMPORT_C void CompressL(TUint8* aTarget,
                            TMemoryUnicodeSource& aSource,
                            TInt aTargetBytes,
                            TInt aSourceElements,
                            TInt* aNumberOfTargetBytes,
                            TInt* aNumberOfSourceElementsConsumed);
	IMPORT_C void FlushL(TUint8* aTarget,
                         TInt aTargetBytes,
                         TInt& aNumberOfTargetBytes);
	};

#endif // __S32UCMP_H_STUB__
