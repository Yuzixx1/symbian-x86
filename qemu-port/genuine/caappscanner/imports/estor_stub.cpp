// estor_stub.cpp -- link-only stubs for the stream/store API that the genuine
// gdi/bitgdi/fbscli sources call but that this tree cannot supply.
//
// Absent component: ESTOR (s32strm/s32std/s32file/s32mem/estor).  Its headers
// are in neither kernelhwsrv/ nor oss.FCL.sf.os.graphics, so
// genuine/gdi/imports/inc/*.h declares the subset the sources use and this
// unit gives it bodies.
//
// There is no stream buffer behind these classes (MStreamBuf belongs to
// ESTOR), so every transfer leaves with KErrNotSupported instead of silently
// returning garbage.  That is the honest state of a DLL built without the
// stream store: gdi/bitgdi/fbscli link, load and export correctly, while
// serialisation-dependent paths (stored pictures, printer model stores) are
// unavailable until ESTOR is ported.
#include <s32std.h>
#include <s32strm.h>
#include <e32std.h>
#include <e32base.h>

// ---------------------------------------------------------------------------
// stream bookkeeping
// ---------------------------------------------------------------------------
RReadStream::RReadStream() : iBuf(0) {}
RWriteStream::RWriteStream() : iBuf(0) {}

// ---------------------------------------------------------------------------
// transfers: no buffer, so every one of them leaves
// ---------------------------------------------------------------------------
TInt RReadStream::ReadL(TAny*,TInt) { User::Leave(KErrNotSupported); return KErrNone; }
void RReadStream::ReadL(TDes8&) { User::Leave(KErrNotSupported); }
void RReadStream::ReadL(TDes8&,TInt) { User::Leave(KErrNotSupported); }
void RReadStream::ReadL(TDes16&) { User::Leave(KErrNotSupported); }
void RReadStream::ReadL(TDes16&,TInt) { User::Leave(KErrNotSupported); }
TInt8 RReadStream::ReadInt8L() { User::Leave(KErrNotSupported); return 0; }
TUint8 RReadStream::ReadUint8L() { User::Leave(KErrNotSupported); return 0; }
TInt16 RReadStream::ReadInt16L() { User::Leave(KErrNotSupported); return 0; }
TUint16 RReadStream::ReadUint16L() { User::Leave(KErrNotSupported); return 0; }
TInt32 RReadStream::ReadInt32L() { User::Leave(KErrNotSupported); return 0; }
TUint32 RReadStream::ReadUint32L() { User::Leave(KErrNotSupported); return 0; }
TInt RReadStream::PushL(const TDesC8&) { User::Leave(KErrNotSupported); return KErrNone; }
void RReadStream::Pop() { User::Leave(KErrNotSupported); }

void RWriteStream::WriteL(const TAny*,TInt) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteL(const TDesC8&) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteL(const TDesC8&,TInt) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteL(const TDesC16&) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteInt8L(TInt8) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteUint8L(TUint8) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteInt16L(TInt16) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteUint16L(TUint16) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteInt32L(TInt32) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteUint32L(TUint32) { User::Leave(KErrNotSupported); }
TInt RWriteStream::PushL() { User::Leave(KErrNotSupported); return KErrNone; }
void RWriteStream::Pop() { User::Leave(KErrNotSupported); }

// ---------------------------------------------------------------------------
// TStreamId and the descriptor streams
// ---------------------------------------------------------------------------
void TStreamId::InternalizeL(RReadStream& aStream)
	{ iId=aStream.ReadUint32L(); }
void TStreamId::ExternalizeL(RWriteStream& aStream) const
	{ aStream.WriteUint32L(iId); }

RDesWriteStream::RDesWriteStream() {}
RDesWriteStream::RDesWriteStream(TDes8&) { User::Leave(KErrNotSupported); }
void RDesWriteStream::OpenL(TDes8&) { User::Leave(KErrNotSupported); }
void RDesWriteStream::Close() {}
void RDesWriteStream::CommitL() { User::Leave(KErrNotSupported); }

RDesReadStream::RDesReadStream() {}
RDesReadStream::RDesReadStream(const TDesC8&) { User::Leave(KErrNotSupported); }
void RDesReadStream::OpenL(const TDesC8&) { User::Leave(KErrNotSupported); }
void RDesReadStream::Close() {}

// ---------------------------------------------------------------------------
// store-backed streams
// ---------------------------------------------------------------------------
RStoreReadStream::RStoreReadStream() {}
RStoreReadStream::RStoreReadStream(const CStreamStore&,TStreamId) {}
void RStoreReadStream::OpenLC(const CStreamStore&,TStreamId) { User::Leave(KErrNotSupported); }
void RStoreReadStream::OpenL(const CStreamStore&,TStreamId) { User::Leave(KErrNotSupported); }
void RStoreReadStream::Close() {}

RStoreWriteStream::RStoreWriteStream() {}
RStoreWriteStream::RStoreWriteStream(TStreamId,const CStreamStore&) {}
TStreamId RStoreWriteStream::CreateLC(const CStreamStore&)
	{ User::Leave(KErrNotSupported); return TStreamId(); }
TStreamId RStoreWriteStream::CreateL(const CStreamStore&)
	{ User::Leave(KErrNotSupported); return TStreamId(); }
void RStoreWriteStream::OpenLC(TStreamId,const CStreamStore&) { User::Leave(KErrNotSupported); }
void RStoreWriteStream::OpenL(TStreamId,const CStreamStore&) { User::Leave(KErrNotSupported); }
void RStoreWriteStream::ReplaceLC(TStreamId,const CStreamStore&) { User::Leave(KErrNotSupported); }
void RStoreWriteStream::ReplaceL(TStreamId,const CStreamStore&) { User::Leave(KErrNotSupported); }
void RStoreWriteStream::CommitL() { User::Leave(KErrNotSupported); }
void RStoreWriteStream::Close() {}

RMemReadStream::RMemReadStream() {}
RMemReadStream::RMemReadStream(const TAny*,TInt) { User::Leave(KErrNotSupported); }
void RMemReadStream::OpenL(const TAny*,TInt) { User::Leave(KErrNotSupported); }

RMemWriteStream::RMemWriteStream() {}
RMemWriteStream::RMemWriteStream(TAny*,TInt) { User::Leave(KErrNotSupported); }
void RMemWriteStream::OpenL(TAny*,TInt) { User::Leave(KErrNotSupported); }
void RMemWriteStream::CommitL() { User::Leave(KErrNotSupported); }

// ---------------------------------------------------------------------------
// store base classes
// ---------------------------------------------------------------------------
TStreamId CStreamStore::ExtendL() { User::Leave(KErrNotSupported); return TStreamId(); }
void CStreamStore::DeleteL(TStreamId) { User::Leave(KErrNotSupported); }
void CStreamStore::CommitL() { User::Leave(KErrNotSupported); }
TInt CStreamStore::Revert() { User::Leave(KErrNotSupported); return KErrNone; }
TStreamId CStreamStore::Root() const { return TStreamId(); }
void CStreamStore::SetRootL(TStreamId) { User::Leave(KErrNotSupported); }

void CPersistentStore::RevertL() { User::Leave(KErrNotSupported); }
void CFileStore::RevertL() { User::Leave(KErrNotSupported); }
TInt CFileStore::Commit() { User::Leave(KErrNotSupported); return KErrNone; }
const TUidType& CFileStore::Type() const
	{
	static const TUidType type(KNullUid,KNullUid,KNullUid);
	return type;
	}
void CFileStore::SetTypeL(const TUidType&) { User::Leave(KErrNotSupported); }

CDirectFileStore* CDirectFileStore::OpenLC(RFs&,const TDesC&,TUint)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::OpenL(RFs&,const TDesC&,TUint)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::CreateLC(RFs&,const TDesC&,TUint)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::CreateL(RFs&,const TDesC&,TUint)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::ReplaceLC(RFs&,const TDesC&,TUint)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::ReplaceL(RFs&,const TDesC&,TUint)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::NewLC(RFs&,const TDesC&,TUint)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::NewL(RFs&,const TDesC&,TUint)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::NewLC(RFile&) { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::NewL(RFile&) { User::Leave(KErrNotSupported); return 0; }

// ---------------------------------------------------------------------------
// stream buffers and file store factories
// ---------------------------------------------------------------------------
MStreamBuf::~MStreamBuf() {}
void MStreamBuf::PushL() { User::Leave(KErrNotSupported); }

RReadStream::RReadStream(MStreamBuf* aBuf) : iBuf(aBuf) {}

RFileBuf::RFileBuf() {}
void RFileBuf::Attach(RFile&,TInt) { User::Leave(KErrNotSupported); }
void RFileBuf::PushL() { User::Leave(KErrNotSupported); }

static CFileStore* DirectStoreFactoryStub(MStreamBuf&,const TUidType&) { return 0; }
const TFileStoreFactoryFunction KDirectFileStoreFactoryFunction[1] =
	{ &DirectStoreFactoryStub };
CDirectFileStore::CDirectFileStore(RFile&) { User::Leave(KErrNotSupported); }

// ---------------------------------------------------------------------------
// RBufWriteStream (owned by genuine/caappscanner; buffer-backed stream store
// is absent, so the buffer is accepted and every transfer fails closed).
// ---------------------------------------------------------------------------
RBufWriteStream::RBufWriteStream() {}
RBufWriteStream::RBufWriteStream(CBufBase&) {}
void RBufWriteStream::OpenL(CBufBase&) {}
void RBufWriteStream::CommitL() { User::Leave(KErrNotSupported); }
void RBufWriteStream::Close() {}
