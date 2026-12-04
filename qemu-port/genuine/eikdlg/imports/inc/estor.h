// estor.h -- PORT GLUE (eikdlg chunk), not upstream source.
//
// Same surface as the uikon chunk's estor.h substitute, minus its
// CStreamDictionary: this chunk pins the genuine store header (s32std.h from
// persistentstorage/store/INC), which already defines CStreamDictionary, and
// the two definitions clashed.  Bodies remain link stubs.
#ifndef __ESTOR_H_EIKDLG__
#define __ESTOR_H_EIKDLG__

#include <s32std.h>

const TUid KDirectFileStoreLayoutUid = {0x10003A18};

class CDictionaryStore : public CBase
	{
public:
	IMPORT_C TBool IsPresentL(TUid aUid) const;
	IMPORT_C void RemoveL(TUid aUid);
	IMPORT_C void CommitL();
	IMPORT_C TStreamId AtL(TUid aUid) const;
	};

class RFs;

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

#endif // __ESTOR_H_EIKDLG__
