// barsc.h -- SUBSTITUTE for the SDK BAFL compile-time resource reader header.
//
// RResourceFile is the only class the genuine GDI printing support reads back.
// Declarations only; see genuine/gdi/imports/bafl_stub.cpp.
#ifndef __BARSC_H_STUB__
#define __BARSC_H_STUB__

#include <e32std.h>

class RFs;

/** A loaded Symbian resource file (.rsc). */
class RResourceFile
	{
public:
	IMPORT_C RResourceFile();
	IMPORT_C void OpenL(RFs& aFs,const TDesC& aName);
	IMPORT_C void OpenL(RFs& aFs,const TDesC& aName,TUint aFileOffset);
	IMPORT_C void Close();
	IMPORT_C TInt Offset() const;
	IMPORT_C HBufC8* AllocReadL(TInt aResourceId);
	IMPORT_C HBufC8* AllocReadLC(TInt aResourceId);
	IMPORT_C void ReadL(TInt aResourceId,TDes8& aDes);
	IMPORT_C TInt OwnsResourceId(TInt aResourceId) const;
private:
	RFs* iFs;
	TInt iOffset;
	};

#endif
