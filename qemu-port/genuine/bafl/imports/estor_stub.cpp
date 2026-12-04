// estor_stub.cpp -- link-only stubs for the stream/store API the genuine
// apputils sources call but that this tree cannot supply.
//
// Absent component: ESTOR (s32strm/s32std/s32file).  Its headers are in
// neither kernelhwsrv/ nor the upstream repos this programme has, so
// imports/inc/s32strm.h + s32std.h + s32file.h declare the subset the
// fontstore uses (with the genuine call signatures) and this unit gives it
// bodies.
//
// There is no stream buffer behind these classes (MStreamBuf belongs to
// ESTOR), so every transfer leaves KErrNotSupported instead of silently
// returning garbage.  That is the honest state of BAFL.DLL built without
// the stream store: it links, loads and exports correctly, while .gdr font
// file loading (CFontStoreFile::ConstructL's CDirectFileStore path in
// src/FNTBODY.CPP) is unavailable until ESTOR is ported.  Everything else in
// the font store -- CFontStore::NewL/GetNearestFont*/InstallRasterizerL,
// CBitmapFont glyph metrics, COpenFont session caches, shaping -- is genuine
// code that never touches the store.
#include <s32std.h>
#include <s32strm.h>
#include <s32file.h>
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
void MStreamBuf::PushL() { }

RDesWriteStream::RDesWriteStream() {}
void RDesWriteStream::OpenL(TDes8&) { User::Leave(KErrNotSupported); }
void RDesWriteStream::Close() { }
void RDesWriteStream::CommitL() { User::Leave(KErrNotSupported); }
RDesReadStream::RDesReadStream() {}
void RDesReadStream::OpenL(const TDesC8&) { User::Leave(KErrNotSupported); }
void RDesReadStream::Close() { }

// ---------------------------------------------------------------------------
// stores: no store is behind them (see imports/inc/s32std.h)
// ---------------------------------------------------------------------------
CStreamStore::CStreamStore() {}
CStreamStore::~CStreamStore() {}
TStreamId CStreamStore::ExtendL() { User::Leave(KErrNotSupported); return KNullStreamId; }
void CStreamStore::DeleteL(TStreamId) { User::Leave(KErrNotSupported); }
void CStreamStore::CommitL() { User::Leave(KErrNotSupported); }
TStreamId CStreamStore::Root() const
	{ return TStreamId(0); }
void CStreamStore::SetRootL(TStreamId) { User::Leave(KErrNotSupported); }

CFileStore::CFileStore() : iType(), iRoot(0) {}
CFileStore::~CFileStore() {}
const TUidType& CFileStore::Type() const
	{ return iType; }
void CFileStore::SetTypeL(const TUidType&)
	{ User::Leave(KErrNotSupported); }

CDirectFileStore::CDirectFileStore(RFile&) {}
CDirectFileStore* CDirectFileStore::FromLC(RFile&)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::OpenLC(RFs&,const TDesC&,TUint)
	{ User::Leave(KErrNotSupported); return 0; }
CDirectFileStore::~CDirectFileStore() {}

// ---------------------------------------------------------------------------
// store-rooted and file streams
// ---------------------------------------------------------------------------
RStoreReadStream::RStoreReadStream() {}
RStoreReadStream::RStoreReadStream(const CStreamStore&,TStreamId) {}
void RStoreReadStream::OpenLC(const CStreamStore&,TStreamId)
	{ User::Leave(KErrNotSupported); }
void RStoreReadStream::OpenL(const CStreamStore&,TStreamId)
	{ User::Leave(KErrNotSupported); }
void RStoreReadStream::Close() {}

RStoreWriteStream::RStoreWriteStream() {}
TStreamId RStoreWriteStream::CreateLC(const CStreamStore&)
	{ User::Leave(KErrNotSupported); return KNullStreamId; }
void RStoreWriteStream::OpenLC(TStreamId,const CStreamStore&)
	{ User::Leave(KErrNotSupported); }
void RStoreWriteStream::CommitL() { User::Leave(KErrNotSupported); }
void RStoreWriteStream::Close() {}

RMemReadStream::RMemReadStream() {}
RMemReadStream::RMemReadStream(const TAny*,TInt) {}
void RMemReadStream::OpenL(const TAny*,TInt) { User::Leave(KErrNotSupported); }

RMemWriteStream::RMemWriteStream() {}
RMemWriteStream::RMemWriteStream(TAny*,TInt) {}
void RMemWriteStream::OpenL(TAny*,TInt) { User::Leave(KErrNotSupported); }
void RMemWriteStream::CommitL() { User::Leave(KErrNotSupported); }

RFileBuf::RFileBuf() : iFile(0), iPos(0) {}
void RFileBuf::Attach(RFile& aFile)
	{ iFile=&aFile; iPos=0; }
TInt RFileBuf::TellL() const
	{ return iPos; }
void RFileBuf::SeekL(TInt aPos)
	{ iPos=aPos; if (iPos<0) iPos=0; }
TInt RFileBuf::DoRead(TAny*,TInt)
	{ User::Leave(KErrNotSupported); return 0; }
void RFileBuf::DoWrite(const TAny*,TInt)
	{ User::Leave(KErrNotSupported); }

RFileReadStream::RFileReadStream() {}
RFileReadStream::RFileReadStream(RFs&,const TDesC&,TUint) {}
TInt RFileReadStream::Open(RFs&,const TDesC&,TUint)
	{ return KErrNotSupported; }
void RFileReadStream::Close() {}

RFileWriteStream::RFileWriteStream() {}
RFileWriteStream::RFileWriteStream(RFs&,const TDesC&,TUint) {}
TInt RFileWriteStream::Create(RFs&,const TDesC&,TUint)
	{ return KErrNotSupported; }
TInt RFileWriteStream::Replace(RFs&,const TDesC&,TUint)
	{ return KErrNotSupported; }
TInt RFileWriteStream::Open(RFs&,const TDesC&,TUint)
	{ return KErrNotSupported; }
void RFileWriteStream::Close() {}
void RFileWriteStream::CommitL() { User::Leave(KErrNotSupported); }

MStreamBuf::~MStreamBuf() {}

// ---------------------------------------------------------------------------
// CStreamDictionary / CDictionaryStore (BAFL's CClipboard needs them; see
// imports/inc/s32stor.h).  No store is behind them: every open/transfer
// leaves KErrNotSupported, so a clipboard read/write fails loudly instead of
// returning an empty dictionary.
// ---------------------------------------------------------------------------
CStreamDictionary* CStreamDictionary::NewL()
	{ User::Leave(KErrNotSupported); return 0; }
CStreamDictionary* CStreamDictionary::NewLC()
	{ User::Leave(KErrNotSupported); return 0; }
CStreamDictionary::~CStreamDictionary() {}
CStreamDictionary::CStreamDictionary() {}
void CStreamDictionary::ExternalizeL(RWriteStream&) const
	{ User::Leave(KErrNotSupported); }
void CStreamDictionary::InternalizeL(RReadStream&)
	{ User::Leave(KErrNotSupported); }
void CStreamDictionary::AssignL(TUid,TStreamId)
	{ User::Leave(KErrNotSupported); }
TStreamId CStreamDictionary::At(TUid) const
	{ return KNullStreamId; }
void CStreamDictionary::Remove(TUid) {}
TBool CStreamDictionary::IsNull() const
	{ return ETrue; }

CDictionaryStore::CDictionaryStore() {}
CDictionaryStore::~CDictionaryStore() {}
TBool CDictionaryStore::IsPresentL(TUid) const
	{ User::Leave(KErrNotSupported); return EFalse; }
void CDictionaryStore::RemoveL(TUid)
	{ User::Leave(KErrNotSupported); }

void RWriteStream::WriteReal64L(TReal64 aValue)
	{ User::Leave(KErrNotSupported); }
TReal64 RReadStream::ReadReal64L()
	{ User::Leave(KErrNotSupported); return 0.0; }
CDirectFileStore* CDirectFileStore::NewL(RFile&)
	{ User::Leave(KErrNotSupported); return 0; }

RDesWriteStream::RDesWriteStream(TDes8&) {}
RDesReadStream::RDesReadStream(const TDesC8&) {}
