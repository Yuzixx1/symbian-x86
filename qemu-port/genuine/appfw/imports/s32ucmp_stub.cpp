// s32ucmp bodies for the substitute header.  PORT GLUE, not upstream source.
// The only caller, CApaResourceFileWriterBase::AsCompressedUnicodeLC
// (APGICNFL.CPP), has no caller anywhere in this workspace; these leave with
// KErrNotSupported rather than emit bytes that are not the genuine compressed-
// unicode format.
#include <s32ucmp.h>

TMemoryUnicodeSource::TMemoryUnicodeSource(const TUint16* aPtr) : iPtr(aPtr) {}

TInt TUnicodeCompressor::CompressedSizeL(TMemoryUnicodeSource&, TInt)
	{ User::Leave(KErrNotSupported); return 0; }

void TUnicodeCompressor::CompressL(TUint8*, TMemoryUnicodeSource&, TInt,
                                   TInt, TInt*, TInt*)
	{ User::Leave(KErrNotSupported); }

void TUnicodeCompressor::FlushL(TUint8*, TInt, TInt&)
	{ User::Leave(KErrNotSupported); }
