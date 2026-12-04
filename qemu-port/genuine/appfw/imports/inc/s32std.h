// s32std.h -- SUBSTITUTE for the Symbian SDK store headers (see s32strm.h).
//
// Declares the store/stream subset the genuine APLIST/APSERV sources use.  The
// real ESTOR component is not present in this tree, so the bodies are link-only
// stubs (genuine/aplist/imports/estor_stub.cpp and the build's generated
// imports/<module>_stubs.S).  Nothing here serialises yet.
#ifndef __S32STD_H_STUB__
#define __S32STD_H_STUB__

#include <s32strm.h>

class RFs;
class RFile;
class CStreamStore;
class MStreamBuf;

/** Read stream rooted at a store entry. */
class RStoreReadStream : public RReadStream
	{
public:
	IMPORT_C RStoreReadStream();
	IMPORT_C RStoreReadStream(const CStreamStore& aStore,TStreamId anId);
	IMPORT_C void OpenLC(const CStreamStore& aStore,TStreamId anId);
	IMPORT_C void OpenL(const CStreamStore& aStore,TStreamId anId);
	IMPORT_C void Close();
	};

/** Write stream rooted at a store entry. */
class RStoreWriteStream : public RWriteStream
	{
public:
	IMPORT_C RStoreWriteStream();
	IMPORT_C RStoreWriteStream(TStreamId anId,const CStreamStore& aStore);
	IMPORT_C TStreamId CreateLC(const CStreamStore& aStore);
	IMPORT_C TStreamId CreateL(const CStreamStore& aStore);
	IMPORT_C void OpenLC(TStreamId anId,const CStreamStore& aStore);
	IMPORT_C void OpenL(TStreamId anId,const CStreamStore& aStore);
	IMPORT_C void ReplaceLC(TStreamId anId,const CStreamStore& aStore);
	IMPORT_C void ReplaceL(TStreamId anId,const CStreamStore& aStore);
	IMPORT_C void CommitL();
	IMPORT_C void Close();
	};

/** Abstract writable store: the minimum needed to declare the serialised API. */
class CStreamStore : public CBase
	{
public:
	IMPORT_C TStreamId ExtendL();
	IMPORT_C void DeleteL(TStreamId anId);
	IMPORT_C void CommitL();
	IMPORT_C TInt Revert();
	IMPORT_C TStreamId Root() const;
	IMPORT_C void SetRootL(TStreamId anId);
	IMPORT_C TStreamPos Position(TStreamId anId) const;   // APAMDR's CopyStoreL
	};

/** Persistent (file-backed) store base. */
class CPersistentStore : public CStreamStore
	{
public:
	IMPORT_C void RevertL();
	};

/** File store. */
class RFs;
class RFile;

class CFileStore : public CPersistentStore
	{
public:
	IMPORT_C void RevertL();
	IMPORT_C TInt Commit();
	IMPORT_C const TUidType& Type() const;
	IMPORT_C void SetTypeL(const TUidType& aType);
	// The factory forms apaproc.cpp uses; with no store backend they leave.
	IMPORT_C static CFileStore* OpenLC(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C static CFileStore* FromL(const RFile& aFile);
	};

/** File-backed stream buffer (ESTOR). */
class RFileBuf : public MStreamBuf
	{
public:
	IMPORT_C RFileBuf();
	IMPORT_C void Attach(RFile& aFile,TInt aPos);
	IMPORT_C void PushL();
	};

typedef CFileStore* (*TFileStoreFactoryFunction)(MStreamBuf& aBuf,const TUidType& aType);
extern const TFileStoreFactoryFunction KDirectFileStoreFactoryFunction[1];

/** Direct file store: the store kind APPARC's cache files use. */
class CDirectFileStore : public CFileStore
	{
public:
	IMPORT_C CDirectFileStore(RFile& aFile);
	IMPORT_C static CDirectFileStore* OpenLC(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C static CDirectFileStore* OpenL(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C static CDirectFileStore* CreateLC(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C static CDirectFileStore* CreateL(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C static CDirectFileStore* ReplaceLC(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C static CDirectFileStore* ReplaceL(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C static CDirectFileStore* NewLC(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C static CDirectFileStore* NewL(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C static CDirectFileStore* NewLC(RFile& aFile);
	IMPORT_C static CDirectFileStore* NewL(RFile& aFile);
	};

#endif // __S32STD_H_STUB__
