// estor.h -- SUBSTITUTE for the SDK ESTOR header (see s32strm.h).  PORT GLUE.
//
// The dictionary-store surface.  APLIST/APSERV declare their cache handling in
// terms of streams and file stores only, so this file carries the store layout
// UIDs and the dictionary store base that the apparc headers name.
#ifndef __ESTOR_H_STUB__
#define __ESTOR_H_STUB__

#include <s32std.h>
#include <e32uid.h>

// Store layout UIDs from the SDK estor.h.  Only the .mbm store type tags use
// them; ESTOR itself is absent, so they are carried for source compatibility
// and their values are the published ones, not verifiable from this tree.
const TUid KDirectFileStoreLayoutUid={0x10003A18};
const TUid KWriteOnceFileStoreLayoutUid={0x10003A19};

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
	IMPORT_C static CDictionaryFileStore* OpenLC(RFs& aFs,const TDesC& aName,TUid aUid);
	IMPORT_C static CDictionaryFileStore* OpenL(RFs& aFs,const TDesC& aName,TUid aUid);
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

/** Embedded store: a file store whose host is a stream buffer inside another
    document's file.  APAMDR.CPP creates one over a store write stream, reads
    one back with FromL, and detaches/re-attaches the host while copying a
    door's store into a memory buffer.  No store backend here, so every
    content-creating operation leaves like the rest of the substitute ESTOR. */
class CEmbeddedStore : public CFileStore
	{
public:
	IMPORT_C static CEmbeddedStore* NewL(RWriteStream& aStream);
	IMPORT_C static CEmbeddedStore* NewLC(RWriteStream& aStream);
	IMPORT_C static CEmbeddedStore* FromL(RReadStream& aSource);
	IMPORT_C static CEmbeddedStore* FromLC(RReadStream& aSource);
	IMPORT_C CEmbeddedStore(MStreamBuf* aHost);
	IMPORT_C MStreamBuf* Host() const;
	IMPORT_C void Detach();
	IMPORT_C void Reattach(MStreamBuf* aHost);
	};

#endif // __ESTOR_H_STUB__
