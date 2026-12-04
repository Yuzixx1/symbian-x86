// s32std.h -- SUBSTITUTE for the Symbian SDK store headers (see s32strm.h).
//
// Declares the persistent-store subset that the genuine gdi/bitgdi/fbscli
// sources use.  Implementations are link-only stubs in
// genuine/gdi/imports/estor_stub.cpp: the real ESTOR (stream store) component
// is not present in this tree, so the DLLs built here can serialise nothing
// yet.  Every stub aborts with a defined panic code rather than pretending to
// succeed.
#ifndef __S32STD_H_STUB__
#define __S32STD_H_STUB__

#include <s32strm.h>

class CBufBase;
class CStreamStore;
class MStreamBuf;
class RFs;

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

/** Read/write stream on a memory buffer. */
class RMemReadStream : public RReadStream
	{
public:
	IMPORT_C RMemReadStream();
	IMPORT_C RMemReadStream(const TAny* aPtr,TInt aLength);
	IMPORT_C void OpenL(const TAny* aPtr,TInt aLength);
	};

class RMemWriteStream : public RWriteStream
	{
public:
	IMPORT_C RMemWriteStream();
	IMPORT_C RMemWriteStream(TAny* aPtr,TInt aMaxLength);
	IMPORT_C void OpenL(TAny* aPtr,TInt aMaxLength);
	IMPORT_C void CommitL();
	};

/** Write stream onto a dynamic buffer (CBufBase).  cautils.h MarshalDataL. */
class RBufWriteStream : public RWriteStream
	{
public:
	IMPORT_C RBufWriteStream();
	IMPORT_C RBufWriteStream(CBufBase& aBuf);
	IMPORT_C void OpenL(CBufBase& aBuf);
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
	};

class CStreamDictionary;
class CFileStore;
class RFile;

/** File-backed stream buffer (ESTOR). */
class RFileBuf : public MStreamBuf
	{
public:
	IMPORT_C RFileBuf();
	IMPORT_C void Attach(RFile& aFile,TInt aPos);
	IMPORT_C void PushL();
	};

/** Factory used by CFileStore to build the concrete store for a file. */
typedef CFileStore* (*TFileStoreFactoryFunction)(MStreamBuf& aBuf,const TUidType& aType);
extern const TFileStoreFactoryFunction KDirectFileStoreFactoryFunction[1];

/** Persistent (file-backed) store base. */
class CPersistentStore : public CStreamStore
	{
public:
	IMPORT_C void RevertL();
	};

class CFileStore : public CPersistentStore
	{
public:
	IMPORT_C void RevertL();
	IMPORT_C TInt Commit();
	IMPORT_C const TUidType& Type() const;
	IMPORT_C void SetTypeL(const TUidType& aType);
	};

/** Direct file store: the only file store the cited sources open. */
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

#endif
