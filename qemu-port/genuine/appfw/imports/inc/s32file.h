// s32file.h -- SUBSTITUTE SDK header (file-based stores).  PORT GLUE.
//
// The SDK splits the file stores across s32file.h (the file streams) and
// s32std.h (the store base classes); both are absent from this tree, so this
// file declares the file-stream surface and forwards to the substitute store
// declarations.  See s32strm.h.
#ifndef __S32FILE_H_STUB__
#define __S32FILE_H_STUB__

#include <s32std.h>
#include <f32file.h>

/** Read stream over a file (aplapplist.cpp reads its app-list/ROM-version
    cache files through it, apserv's apsscan/non-native readers likewise). */
class RFileReadStream : public RReadStream
	{
public:
	IMPORT_C RFileReadStream();
	IMPORT_C RFileReadStream(RFile& aFile,TInt aPos);
	IMPORT_C TInt Open(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C void OpenL(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C void OpenLC(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C void Attach(RFile& aFile);
	IMPORT_C void Attach(RFile& aFile,TInt aPos);
	IMPORT_C void Close();
	};

/** Write stream over a file (the app-list cache writer and the non-native
    registration updater). */
class RFileWriteStream : public RWriteStream
	{
public:
	IMPORT_C RFileWriteStream();
	IMPORT_C RFileWriteStream(RFile& aFile,TInt aPos);
	IMPORT_C TInt Create(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C TInt Replace(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C TInt Temp(RFs& aFs,const TDesC& aName,TFileName& aTempName,TUint aFileMode);
	IMPORT_C void CreateL(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C void CreateLC(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C void ReplaceL(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C void ReplaceLC(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C void Attach(RFile& aFile);
	IMPORT_C void Attach(RFile& aFile,TInt aPos);
	IMPORT_C void CommitL();
	IMPORT_C void Close();
	};

#endif // __S32FILE_H_STUB__
