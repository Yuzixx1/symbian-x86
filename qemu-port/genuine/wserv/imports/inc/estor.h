// estor.h -- SUBSTITUTE for the SDK ESTOR header (see s32strm.h).
//
// Adds the persistent dictionary-store surface used by the genuine GDI
// printing support (CPrinterDevice::RestorePropertiesL/StorePropertiesL).
// Implementations are link-only stubs in genuine/gdi/imports/estor_stub.cpp.
#ifndef __ESTOR_H_STUB__
#define __ESTOR_H_STUB__

#include <s32std.h>

// Store layout UIDs from the SDK estor.h.  Only the .mbm/.pdr store type tags
// use them, and ESTOR itself is absent, so they are carried for source
// compatibility (value not verifiable from this tree: no estor header here).
const TUid KDirectFileStoreLayoutUid={0x10003A18};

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

/** The system dictionary store (\\system.ini). */
class CDictionaryFileStore : public CDictionaryStore
	{
public:
	IMPORT_C static CDictionaryFileStore* NewLC(RFs& aFs,const TDesC& aName,TUid aUid);
	IMPORT_C static CDictionaryFileStore* NewL(RFs& aFs,const TDesC& aName,TUid aUid);
	IMPORT_C static CDictionaryFileStore* SystemLC(RFs& aFs);
	IMPORT_C static CDictionaryFileStore* SystemL(RFs& aFs);
	};

class RDictionaryReadStream : public RReadStream
	{
public:
	IMPORT_C void OpenLC(const CDictionaryStore& aStore,TUid aUid);
	IMPORT_C void OpenL(const CDictionaryStore& aStore,TUid aUid);
	};

class RDictionaryWriteStream : public RWriteStream
	{
public:
	IMPORT_C void AssignLC(const CDictionaryStore& aStore,TUid aUid);
	IMPORT_C void AssignL(const CDictionaryStore& aStore,TUid aUid);
	IMPORT_C void CommitL();
	};

#endif
