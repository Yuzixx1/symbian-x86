// bautils.h -- SUBSTITUTE for the SDK BAFL utility header.
//
// Only the two calls the genuine GDI printing support makes (locating the
// nearest language variant of a resource file) are declared.  Implementations
// are link-only stubs: without BAFL there is no locale search, so both answer
// the neutral way (the file is already the nearest variant / it does not
// exist).  See genuine/gdi/imports/bafl_stub.cpp.
#ifndef __BAUTILS_H_STUB__
#define __BAUTILS_H_STUB__

#include <e32std.h>

class RFs;

class BaflUtils
	{
public:
	IMPORT_C static TInt NearestLanguageFile(const RFs& aFs,TFileName& aFileName);
	IMPORT_C static TInt NearestLanguageFile(RFs& aFs,TFileName& aFileName,TBool aExisting);
	IMPORT_C static TBool FileExists(const RFs& aFs,const TDesC& aFileName);
	};

#endif
