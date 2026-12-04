// barsread.h -- SUBSTITUTE for the SDK BAFL resource-reader header.
//
// BAFL is not in this tree.  TResourceReader is the only part of it that the
// genuine GDI printing support uses (to read printer model names out of .rsc
// files).  Declarations only; see genuine/gdi/imports/bafl_stub.cpp.
#ifndef __BARSREAD_H_STUB__
#define __BARSREAD_H_STUB__

#include <e32std.h>

/** Reads typed values out of a resource buffer. */
class TResourceReader
	{
public:
	IMPORT_C void SetBuffer(const TDesC8* aBuffer);
	IMPORT_C TInt16 ReadInt16();
	IMPORT_C TUint16 ReadUint16();
	IMPORT_C TInt32 ReadInt32();
	IMPORT_C TUint32 ReadUint32();
	IMPORT_C TPtrC ReadTPtrC();
	IMPORT_C TPtrC8 ReadTPtrC8();
	IMPORT_C void ReadL(TDes& aDes);
	};

#endif
