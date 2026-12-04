// s32std.h -- SUBSTITUTE for the Symbian SDK store header of the same name,
// for the GENUINE BAFL.DLL build only (genuine/fonts/fntstr/).
//
// The real ESTOR (stream store) component is not in this tree, so this
// declares the subset the genuine fontstore sources use, with the genuine
// signatures apputils sources call (CFileStore::Type() returns a
// `const TUid*` array that the sources index, CDirectFileStore::FromLC takes
// the opened RFile, RStoreReadStream opens on any CStreamStore).
// Implementations are link-only stubs in ../estor_stub.cpp: there is no
// stream store behind them, so every transfer/store open leaves
// KErrNotSupported rather than silently returning garbage.  .gdr font file
// loading therefore needs a ported ESTOR; everything else in the font store
// is genuine code that never touches the store.
#ifndef __S32STD_H_BAFL_STUB__
#define __S32STD_H_BAFL_STUB__

#include <s32strm.h>

class CStreamStore;
class MStreamBuf;
class RFs;
class RFile;

/** Null stream id, as the SDK spells them. */
const TUint32 KNullStreamIdValue = 0;
constexpr TStreamId KNullStreamId(0);

/** Direct file store layout UID (genuine value, pcstore/inc/directfilestore.h). */
const TUid KDirectFileStoreLayoutUid = {0x10000037};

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
	IMPORT_C TStreamId CreateLC(const CStreamStore& aStore);
	IMPORT_C void OpenLC(TStreamId anId,const CStreamStore& aStore);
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

/** A store of streams keyed by TStreamId (ESTOR's CStreamStore). */
class CStreamStore : public CBase
	{
public:
	IMPORT_C TStreamId ExtendL();
	IMPORT_C void DeleteL(TStreamId anId);
	IMPORT_C void CommitL();
	IMPORT_C TInt Revert();
	IMPORT_C TStreamId Root() const;
	IMPORT_C void SetRootL(TStreamId anId);
protected:
	IMPORT_C CStreamStore();
	IMPORT_C ~CStreamStore();
	};

/** A stream store rooted in a file (ESTOR's CFileStore). */
class CFileStore : public CStreamStore
	{
public:
	IMPORT_C const TUidType& Type() const;
	IMPORT_C void SetTypeL(const TUidType& aType);
	IMPORT_C ~CFileStore();
protected:
	IMPORT_C CFileStore();
protected:
	TUidType iType;
	TStreamId iRoot;
	};

/** Direct-mode file store (ESTOR's CDirectFileStore): read-only here. */
class CDirectFileStore : public CFileStore
	{
public:
	IMPORT_C CDirectFileStore(RFile& aFile);
	IMPORT_C static CDirectFileStore* NewL(RFile& aFile);
	IMPORT_C static CDirectFileStore* FromLC(RFile& aFile);
	IMPORT_C static CDirectFileStore* OpenLC(RFs& aFs,const TDesC& aName,TUint aFileMode);
	IMPORT_C ~CDirectFileStore();
	};

#endif
