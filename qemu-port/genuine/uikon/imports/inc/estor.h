// estor.h -- PORT GLUE, not upstream source.
//
// Store/dictionary surface (ESTOR).  Superset of the graphics chunk's
// substitute (genuine/gdi/imports/inc/estor.h): CEikApplication opens an
// application's .ini dictionary store with the static OpenL/OpenLC, which the
// GDI substitute does not declare.
//
// CStreamDictionary is GONE from this substitute (build_eikdlg.py pattern):
// this build pins the GENUINE s32std.h (persistentstorage/store/INC), which
// already defines the real CStreamDictionary, and the two definitions
// clashed.  ESTOR.DLL is a resident genuine image; the genuine shape is the
// one the port links against.
#ifndef __ESTOR_H_STUB__
#define __ESTOR_H_STUB__

#include <s32std.h>

// Store layout UID from the SDK estor.h; only store type tags use it, and ESTOR
// itself is absent, so it is carried for source compatibility (value not
// verifiable from this tree: no estor header here).
const TUid KDirectFileStoreLayoutUid = {0x10003A18};

/** Dictionary of UID-keyed streams inside a store. */
class CDictionaryStore : public CBase
	{
public:
	IMPORT_C TBool IsPresentL(TUid aUid) const;
	IMPORT_C void RemoveL(TUid aUid);
	IMPORT_C void CommitL();
	IMPORT_C TStreamId AtL(TUid aUid) const;
	};

class RFs;

/** A dictionary store backed by a file (an application's .ini file). */
class CDictionaryFileStore : public CDictionaryStore
	{
public:
	IMPORT_C static CDictionaryFileStore* NewLC(RFs& aFs, const TDesC& aName,
	                                           TUid aUid);
	IMPORT_C static CDictionaryFileStore* NewL(RFs& aFs, const TDesC& aName,
	                                          TUid aUid);
	IMPORT_C static CDictionaryFileStore* OpenLC(RFs& aFs, const TDesC& aName,
	                                            TUid aUid);
	IMPORT_C static CDictionaryFileStore* OpenL(RFs& aFs, const TDesC& aName,
	                                           TUid aUid);
	IMPORT_C static CDictionaryFileStore* SystemLC(RFs& aFs);
	IMPORT_C static CDictionaryFileStore* SystemL(RFs& aFs);
	};

class RDictionaryReadStream : public RReadStream
	{
public:
	IMPORT_C void OpenLC(const CDictionaryStore& aStore, TUid aUid);
	IMPORT_C void OpenL(const CDictionaryStore& aStore, TUid aUid);
	IMPORT_C void Close();
	};

class RDictionaryWriteStream : public RWriteStream
	{
public:
	IMPORT_C void AssignLC(const CDictionaryStore& aStore, TUid aUid);
	IMPORT_C void AssignL(const CDictionaryStore& aStore, TUid aUid);
	IMPORT_C void CommitL();
	};

#endif // __ESTOR_H_STUB__
