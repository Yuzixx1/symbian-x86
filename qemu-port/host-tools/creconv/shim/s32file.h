// Host shim for Symbian s32file.h — bridges the genuine estor API used by
// cregen.cpp (CDirectFileStore, RStoreWriteStream, RStoreReadStream,
// RFileBuf) onto the genuine host pcstore implementation
// (persistentstorage/store/pcstore), which emits the UID1 0x10000037
// direct-file-store format.
#ifndef __S32FILE_H_SHIM__
#define __S32FILE_H_SHIM__

#include <cstdio>
#include <cstring>

#include "e32base.h"
#include "s32strm.h"
#include "f32file.h"

#include <pcstore/pcstoredef.h>
#include <pcstore/uid.h>
#include <pcstore/streamid.h>
#include <pcstore/checkeduid.h>
#include <pcstore/storewritestream.h>
#include <pcstore/storereadstream.h>
#include <pcstore/directfilestore.h>

const TUid KDirectFileStoreLayoutUid = { 0x10000037 };
const TUid KPermanentFileStoreLayoutUid = { 0x1000003a };
const TInt KDirectFileStoreLayoutUidValue = 0x10000037;

class TStreamId
	{
public:
	inline TStreamId() : iValue(0) {}
	inline TStreamId(TUint32 aValue) : iValue(aValue) {}
	inline TUint32 Value() const { return iValue; }
	inline TBool operator==(const TStreamId& aId) const { return iValue == aId.iValue; }
	inline TBool operator!=(const TStreamId& aId) const { return iValue != aId.iValue; }
private:
	TUint32 iValue;
	};

class CDirectFileStore : public CBase
	{
public:
	// genuine: ReplaceLC(aFs, aName, aMode) — the store type is set with
	// SetTypeL before any stream is created (as cregen.cpp does)
	static CDirectFileStore* ReplaceLC(RFs& /*aFs*/, const TDesC16& aName, TUint /*aMode*/)
		{
		CDirectFileStore* self = new (ELeave) CDirectFileStore();
		self->iFileName = ShimWToA(aName);
		self->iMode = EWrite;
		::ShimCleanupPushL(self);
		return self;
		}
	static CDirectFileStore* FromLC(RFile& aFile)
		{
		CDirectFileStore* self = new (ELeave) CDirectFileStore();
		self->iFileName = aFile.Name();
		self->iMode = ERead;
		self->EnsureCreatedL();
		::ShimCleanupPushL(self);
		return self;
		}
	~CDirectFileStore()
		{
		delete iStore;
		}
	void SetTypeL(const TUidType& aType)
		{
		if (iMode != EWrite)
			User::Leave(KErrAccessDenied);
		if (iStore)
			return; // header already written
		PCStore::TUidType t(MkPcUid(aType[0]), MkPcUid(aType[1]), MkPcUid(aType[2]));
		iStore = PCStore::CDirectFileStore::Replace(iFileName.c_str(), t);
		if (!iStore)
			User::Leave(KErrNoMemory);
		iCreated = ETrue;
		}
	TUidType Type() const
		{
		// the checked-uid header holds UID1..UID3 at offsets 0..11
		FILE* f = fopen(iFileName.c_str(), "rb");
		TUidType type;
		if (f)
			{
			TUint32 u[3] = { 0, 0, 0 };
			if (fread(u, 4, 3, f) == 3)
				{
				type = TUidType(TUid::Uid(u[0]), TUid::Uid(u[1]), TUid::Uid(u[2]));
				}
			fclose(f);
			}
		return type;
		}
	void SetRootL(TStreamId aId)
		{
		EnsureCreatedL();
		iStore->SetRoot(PCStore::TStreamId(aId.Value()));
		}
	TStreamId Root() const
		{
		return TStreamId(iStore->Root().Value());
		}
	void CommitL()
		{
		// pcstore writes its header on SetType/SetRoot; nothing pending here
		}
	void Close()
		{
		delete this;
		}
private:
	CDirectFileStore() : iStore(0), iCreated(EFalse), iMode(EWrite) {}
	enum TMode { ERead, EWrite };
	void EnsureCreatedL()
		{
		if (iCreated)
			return;
		if (iMode == EWrite)
			iStore = PCStore::CDirectFileStore::Replace(iFileName.c_str());
		else
			iStore = PCStore::CDirectFileStore::Open(iFileName.c_str());
		if (!iStore)
			User::Leave(KErrNoMemory);
		iCreated = ETrue;
		}
	static PCStore::TUid MkPcUid(const TUid& aUid)
		{
		PCStore::TUid u;
		u.iUid = (PCStore::TInt32)aUid.iUid;
		return u;
		}
	friend class RStoreWriteStream;
	friend class RStoreReadStream;
	std::string iFileName;
	PCStore::CDirectFileStore* iStore;
	TBool iCreated;
	TMode iMode;
	};

class RStoreWriteStream : public RWriteStream
	{
public:
	RStoreWriteStream() : iStream(0) {}
	~RStoreWriteStream() { delete iStream; }
	TStreamId CreateLC(CDirectFileStore& aStore)
		{
		aStore.EnsureCreatedL();
		PCStore::TStreamId pcId;
		iStream = aStore.iStore->CreateWriteStream(pcId);
		CleanupClosePushL(*this);
		return TStreamId(pcId.Value());
		}
	TStreamId CreateL(CDirectFileStore& aStore)
		{
		aStore.EnsureCreatedL();
		PCStore::TStreamId pcId;
		iStream = aStore.iStore->CreateWriteStream(pcId);
		return TStreamId(pcId.Value());
		}
	virtual void WriteL(const TUint8* aPtr, TInt aLength)
		{
		if (iStream)
			iStream->Write(aPtr, aLength);
		}
	void CommitL()
		{
		// pcstore streams are single-shot: destruction finalizes
		delete iStream;
		iStream = 0;
		}
	void Close()
		{
		delete iStream;
		iStream = 0;
		}
	void Release() { Close(); }
private:
	PCStore::CStoreWriteStream* iStream;
	};

class RStoreReadStream : public RReadStream
	{
public:
	RStoreReadStream() : iStream(0) {}
	~RStoreReadStream() { delete iStream; }
	void OpenLC(CDirectFileStore& aStore, TStreamId aId)
		{
		iStream = aStore.iStore->CreateReadStream(PCStore::TStreamId(aId.Value()));
		CleanupClosePushL(*this);
		}
	void OpenL(CDirectFileStore& aStore, TStreamId aId)
		{
		iStream = aStore.iStore->CreateReadStream(PCStore::TStreamId(aId.Value()));
		}
	virtual void ReadL(TUint8* aPtr, TInt aLength)
		{
		if (iStream)
			iStream->Read(aPtr, aLength);
		}
	void Close()
		{
		delete iStream;
		iStream = 0;
		}
	void Release() { Close(); }
private:
	PCStore::CStoreReadStream* iStream;
	};

// RFileBuf: buffered write stream over an RFile (used by CIniFileOut)
class RFileBuf
	{
public:
	RFileBuf(TInt /*aBufSize*/) : iFile(0) {}
	void Attach(RFile& aFile, TInt /*aPos*/) { iFile = &aFile; }
	void WriteL(const TUint8* aPtr, TInt aLength)
		{
		if (iFile && iFile->Write(TPtrC8(aPtr, aLength)) != KErrNone)
			User::Leave(KErrGeneral);
		}
	void WriteL(const TDesC8& aDes)
		{
		if (iFile && iFile->Write(aDes) != KErrNone)
			User::Leave(KErrGeneral);
		}
	void CommitL() {}
	void Close() { iFile = 0; }
	void Reset() { iFile = 0; }
private:
	RFile* iFile;
	};

#endif // __S32FILE_H_SHIM__
