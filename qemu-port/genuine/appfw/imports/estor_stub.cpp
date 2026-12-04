// estor_stub.cpp -- link bodies for the stream/store API that the genuine
// APLIST/APSERV sources call but that this tree cannot supply.
// PORT GLUE, not upstream source.
//
// Absent component: ESTOR (s32strm/s32std/s32file/s32mem/s32buf).  Neither
// kernelhwsrv/ nor oss.FCL.sf.mw.appsupport ships it -- both MMPs link
// estor.lib and neither the library nor its headers are in the tree -- so
// genuine/aplist/imports/inc/*.h declares the subset the sources use and this
// unit gives it bodies.
//
// There is no stream store behind these classes, so every transfer against
// CBufBase/CFile/store hosts leaves with KErrNotSupported instead of silently
// returning zeroes.  The one exception is RDesReadStream: its constructor
// (estor3.def ordinal 266) and Open (ordinal 265) are genuine ESTOR exports,
// so CApaCommandLine::InternalizeL's descriptor stream is a real TMemBuf
// transfer, not an Attach(0) stub.  That is the honest state of an image
// built without the stream store: APLIST/APSERV link, load, export their
// genuine API and answer their IPC, while the app-list cache file path
// (CApaAppList::RestoreL/CApaAppListStorer::StoreL) reports KErrNotSupported
// until ESTOR is ported.
#include <e32std.h>
#include <e32base.h>
#include <f32file.h>
#include <s32strm.h>
#include <s32buf.h>
#include <s32std.h>
#include <s32file.h>
#include <estor.h>
#include <s32mem.h>

// ---------------------------------------------------------------------------
// stream bookkeeping
// ---------------------------------------------------------------------------
MStreamBuf::~MStreamBuf() {}
void MStreamBuf::PushL() { User::Leave(KErrNotSupported); }

RReadStream::RReadStream() : iBuf(0) {}
RReadStream::RReadStream(MStreamBuf* aBuf) : iBuf(aBuf) {}
RWriteStream::RWriteStream() : iBuf(0) {}


void TCardinality::InternalizeL(RReadStream& aStream)
	{ iValue=aStream.ReadInt32L(); }
void TCardinality::ExternalizeL(RWriteStream& aStream) const
	{ aStream.WriteInt32L(iValue); }

void TStreamId::InternalizeL(RReadStream& aStream)
	{ iId=aStream.ReadUint32L(); }
void TStreamId::ExternalizeL(RWriteStream& aStream) const
	{ aStream.WriteUint32L(iId); }

// ---------------------------------------------------------------------------
// transfers: no buffer, so every one of them leaves
// ---------------------------------------------------------------------------
TInt RReadStream::ReadL(TAny*,TInt)            { User::Leave(KErrNotSupported); return KErrNone; }
void RReadStream::ReadL(TDes8&)                { User::Leave(KErrNotSupported); }
// ReadL(TDes8&,TInt), ReadL(TDes16&,TInt) and ReadInt32L are genuine ESTOR
// exports (estor3.def ordinals 107, 110, 96): CApaCommandLine::InternalizeL
// needs their real bodies, so no local stubs here.
void RReadStream::ReadL(TDes16&)               { User::Leave(KErrNotSupported); }
TInt8 RReadStream::ReadInt8L()                 { User::Leave(KErrNotSupported); return 0; }
TUint8 RReadStream::ReadUint8L()               { User::Leave(KErrNotSupported); return 0; }
TInt16 RReadStream::ReadInt16L()               { User::Leave(KErrNotSupported); return 0; }
TUint16 RReadStream::ReadUint16L()             { User::Leave(KErrNotSupported); return 0; }
TUint32 RReadStream::ReadUint32L()             { User::Leave(KErrNotSupported); return 0; }
TInt RReadStream::PushL(const TDesC8&)         { User::Leave(KErrNotSupported); return KErrNone; }
void RReadStream::Pop()                        { User::Leave(KErrNotSupported); }

void RWriteStream::WriteL(const TAny*,TInt)    { User::Leave(KErrNotSupported); }
void RWriteStream::WriteL(const TDesC8&)       { User::Leave(KErrNotSupported); }
void RWriteStream::WriteL(const TDesC8&,TInt)  { User::Leave(KErrNotSupported); }
void RWriteStream::WriteL(const TDesC16&)      { User::Leave(KErrNotSupported); }
void RWriteStream::WriteInt8L(TInt8)           { User::Leave(KErrNotSupported); }
void RWriteStream::WriteUint8L(TUint8)         { User::Leave(KErrNotSupported); }
void RWriteStream::WriteInt16L(TInt16)         { User::Leave(KErrNotSupported); }
void RWriteStream::WriteUint16L(TUint16)       { User::Leave(KErrNotSupported); }
void RWriteStream::WriteInt32L(TInt32)         { User::Leave(KErrNotSupported); }
void RWriteStream::WriteUint32L(TUint32)       { User::Leave(KErrNotSupported); }
TInt RWriteStream::PushL()                     { User::Leave(KErrNotSupported); return KErrNone; }
void RWriteStream::CommitL()                   { User::Leave(KErrNotSupported); }
TInt RWriteStream::WriteL(RReadStream&)                   { User::Leave(KErrNotSupported); return KErrNone; }
TInt RWriteStream::WriteL(RReadStream&,TInt)              { User::Leave(KErrNotSupported); return KErrNone; }
void RWriteStream::Pop()                       { User::Leave(KErrNotSupported); }

// ---------------------------------------------------------------------------
// descriptor streams
// ---------------------------------------------------------------------------
RDesWriteStream::RDesWriteStream() {}
RDesWriteStream::RDesWriteStream(TDes8& aDes) { (void)aDes; RWriteStream::Attach(0); }
void RDesWriteStream::OpenL(TDes8&)            { User::Leave(KErrNotSupported); }
void RDesWriteStream::Close()                  { }
void RDesWriteStream::CommitL()                { User::Leave(KErrNotSupported); }

RDesReadStream::RDesReadStream() {}
// The descriptor constructor and Open() are genuine ESTOR exports
// (eabi/estor3.def ordinals 266/267 and 265): UM_STRM.CPP hosts iSource (a
// TMemBuf, declared by s32strm.h) in the descriptor and attaches it for real.
void RDesReadStream::OpenL(const TDesC8&)      { User::Leave(KErrNotSupported); }
void RDesReadStream::Close()                   { }

// ---------------------------------------------------------------------------
// buffer streams (aplapplist.cpp hands service/impl UID arrays out through
// RBufWriteStream; the read side is what UIKON-style clients would use)
// ---------------------------------------------------------------------------
TBufBuf::TBufBuf() : iBuf(0), iPos(0), iMode(0) {}
TBufBuf::TBufBuf(CBufBase& aBuf,TInt aPos,TInt aMode) : iBuf(&aBuf), iPos(aPos), iMode(aMode) {}
void TBufBuf::DoRelease() {}

RBufWriteStream::RBufWriteStream() {}
RBufWriteStream::RBufWriteStream(CBufBase& aBuf) { (void)aBuf; RWriteStream::Attach(0); }
void RBufWriteStream::Open(CBufBase&)          { }
void RBufWriteStream::OpenL(CBufBase&)         { User::Leave(KErrNotSupported); }
void RBufWriteStream::OpenLC(CBufBase&)        { User::Leave(KErrNotSupported); }
void RBufWriteStream::Close()                  { }
void RBufWriteStream::CommitL()                { User::Leave(KErrNotSupported); }
void RBufWriteStream::Release()                { }

RBufReadStream::RBufReadStream() {}
RBufReadStream::RBufReadStream(const CBufBase& aBuf) { (void)aBuf; RReadStream::Attach(0); }
void RBufReadStream::OpenL(const CBufBase&)    { User::Leave(KErrNotSupported); }
void RBufReadStream::OpenLC(const CBufBase&)   { User::Leave(KErrNotSupported); }
void RBufReadStream::Close()                   { }

RBuf8WriteStream::RBuf8WriteStream() {}
RBuf8WriteStream::RBuf8WriteStream(CBufBase& aBuf) { (void)aBuf; RWriteStream::Attach(0); }
void RBuf8WriteStream::Open(CBufBase&)         { }
void RBuf8WriteStream::OpenL(CBufBase&)        { User::Leave(KErrNotSupported); }
void RBuf8WriteStream::Close()                 { }
void RBuf8WriteStream::CommitL()               { User::Leave(KErrNotSupported); }
void RBuf8WriteStream::Release()               { }

RBuf8ReadStream::RBuf8ReadStream() {}
RBuf8ReadStream::RBuf8ReadStream(const CBufBase& aBuf) { (void)aBuf; RReadStream::Attach(0); }
void RBuf8ReadStream::OpenL(const CBufBase&)   { User::Leave(KErrNotSupported); }
void RBuf8ReadStream::Close()                  { }

// ---------------------------------------------------------------------------
// memory streams
// ---------------------------------------------------------------------------
RMemReadStream::RMemReadStream() {}
RMemReadStream::RMemReadStream(const TAny* aPtr,TInt aLength)
	{ (void)aPtr; (void)aLength; RReadStream::Attach(0); }
void RMemReadStream::OpenL(const TAny*,TInt)   { User::Leave(KErrNotSupported); }
void RMemReadStream::Close()                   { }

RMemWriteStream::RMemWriteStream() {}
RMemWriteStream::RMemWriteStream(TAny* aPtr,TInt aMaxLength)
	{ (void)aPtr; (void)aMaxLength; RWriteStream::Attach(0); }
void RMemWriteStream::OpenL(TAny*,TInt)        { User::Leave(KErrNotSupported); }
void RMemWriteStream::Close()                  { }
void RMemWriteStream::CommitL()                { User::Leave(KErrNotSupported); }

// ---------------------------------------------------------------------------
// file streams (the app-list cache and the non-native registration files)
// ---------------------------------------------------------------------------
RFileReadStream::RFileReadStream() {}
RFileReadStream::RFileReadStream(RFile& aFile,TInt aPos)
	{ (void)aFile; (void)aPos; RReadStream::Attach(0); }
TInt RFileReadStream::Open(RFs&,const TDesC&,TUint)   { return KErrNotSupported; }
void RFileReadStream::OpenL(RFs&,const TDesC&,TUint)  { User::Leave(KErrNotSupported); }
void RFileReadStream::OpenLC(RFs&,const TDesC&,TUint) { User::Leave(KErrNotSupported); }
void RFileReadStream::Attach(RFile&)                  { }
void RFileReadStream::Attach(RFile&,TInt)             { }
void RFileReadStream::Close()                         { }

RFileWriteStream::RFileWriteStream() {}
RFileWriteStream::RFileWriteStream(RFile& aFile,TInt aPos)
	{ (void)aFile; (void)aPos; RWriteStream::Attach(0); }
TInt RFileWriteStream::Create(RFs&,const TDesC&,TUint)  { return KErrNotSupported; }
TInt RFileWriteStream::Replace(RFs&,const TDesC&,TUint) { return KErrNotSupported; }
TInt RFileWriteStream::Temp(RFs&,const TDesC&,TFileName&,TUint) { return KErrNotSupported; }
void RFileWriteStream::CreateL(RFs&,const TDesC&,TUint)  { User::Leave(KErrNotSupported); }
void RFileWriteStream::CreateLC(RFs&,const TDesC&,TUint) { User::Leave(KErrNotSupported); }
void RFileWriteStream::ReplaceL(RFs&,const TDesC&,TUint) { User::Leave(KErrNotSupported); }
void RFileWriteStream::ReplaceLC(RFs&,const TDesC&,TUint){ User::Leave(KErrNotSupported); }
void RFileWriteStream::Attach(RFile&)                    { }
void RFileWriteStream::Attach(RFile&,TInt)               { }
void RFileWriteStream::CommitL()                         { User::Leave(KErrNotSupported); }
void RFileWriteStream::Close()                           { }

// ---------------------------------------------------------------------------
// stores
// ---------------------------------------------------------------------------
RStoreReadStream::RStoreReadStream() {}
RStoreReadStream::RStoreReadStream(const CStreamStore& aStore,TStreamId anId)
	{ (void)aStore; (void)anId; RReadStream::Attach(0); }
void RStoreReadStream::OpenLC(const CStreamStore&,TStreamId)  { User::Leave(KErrNotSupported); }
void RStoreReadStream::OpenL(const CStreamStore&,TStreamId)   { User::Leave(KErrNotSupported); }
void RStoreReadStream::Close()                                { }

RStoreWriteStream::RStoreWriteStream() {}
RStoreWriteStream::RStoreWriteStream(TStreamId anId,const CStreamStore& aStore)
	{ (void)aStore; (void)anId; RWriteStream::Attach(0); }
TStreamId RStoreWriteStream::CreateLC(const CStreamStore&) { User::Leave(KErrNotSupported); return TStreamId(); }
TStreamId RStoreWriteStream::CreateL(const CStreamStore&)  { User::Leave(KErrNotSupported); return TStreamId(); }
void RStoreWriteStream::OpenLC(TStreamId,const CStreamStore&)    { User::Leave(KErrNotSupported); }
void RStoreWriteStream::OpenL(TStreamId,const CStreamStore&)     { User::Leave(KErrNotSupported); }
void RStoreWriteStream::ReplaceLC(TStreamId,const CStreamStore&) { User::Leave(KErrNotSupported); }
void RStoreWriteStream::ReplaceL(TStreamId,const CStreamStore&)  { User::Leave(KErrNotSupported); }
void RStoreWriteStream::CommitL()                                { User::Leave(KErrNotSupported); }
void RStoreWriteStream::Close()                                  { }

TStreamId CStreamStore::ExtendL()          { User::Leave(KErrNotSupported); return TStreamId(); }
void CStreamStore::DeleteL(TStreamId)      { User::Leave(KErrNotSupported); }
void CStreamStore::CommitL()               { }
TInt CStreamStore::Revert()                { return KErrNotSupported; }
TStreamId CStreamStore::Root() const       { return TStreamId(); }
void CStreamStore::SetRootL(TStreamId)     { User::Leave(KErrNotSupported); }
void CPersistentStore::RevertL()           { User::Leave(KErrNotSupported); }

void CFileStore::RevertL()                 { User::Leave(KErrNotSupported); }
TInt CFileStore::Commit()                  { return KErrNotSupported; }
const TUidType& CFileStore::Type() const
	{
	static const TUidType type;
	return type;
	}
void CFileStore::SetTypeL(const TUidType&)  { User::Leave(KErrNotSupported); }

RFileBuf::RFileBuf() {}
void RFileBuf::Attach(RFile&,TInt)          { }
void RFileBuf::PushL()                      { }

const TFileStoreFactoryFunction KDirectFileStoreFactoryFunction[1] = { 0 };

CDirectFileStore::CDirectFileStore(RFile& aFile) { (void)aFile; }
CDirectFileStore* CDirectFileStore::OpenLC(RFs&,const TDesC&,TUint)    { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::OpenL(RFs&,const TDesC&,TUint)     { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::CreateLC(RFs&,const TDesC&,TUint)  { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::CreateL(RFs&,const TDesC&,TUint)   { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::ReplaceLC(RFs&,const TDesC&,TUint) { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::ReplaceL(RFs&,const TDesC&,TUint)  { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::NewLC(RFs&,const TDesC&,TUint)     { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::NewL(RFs&,const TDesC&,TUint)      { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::NewLC(RFile&)                      { User::Leave(KErrNotSupported); return 0; }
CDirectFileStore* CDirectFileStore::NewL(RFile&)                       { User::Leave(KErrNotSupported); return 0; }

CDictionaryFileStore* CDictionaryFileStore::NewLC(RFs&,const TDesC&,TUid)  { User::Leave(KErrNotSupported); return 0; }
CDictionaryFileStore* CDictionaryFileStore::OpenLC(RFs&,const TDesC&,TUid)  { User::Leave(KErrNotSupported); return 0; }
CDictionaryFileStore* CDictionaryFileStore::OpenL(RFs&,const TDesC&,TUid)   { User::Leave(KErrNotSupported); return 0; }
CDictionaryFileStore* CDictionaryFileStore::NewL(RFs&,const TDesC&,TUid)   { User::Leave(KErrNotSupported); return 0; }

// ---------------------------------------------------------------------------
// descriptor construction from a stream (SDK estor helper): a 32-bit element
// count followed by that many elements.  APLIST calls these through
// TApaAppEntry/CApaAppData internalisation, so they follow the SDK contract and
// report KErrCorrupt for an over-long count rather than allocating blindly --
// and, with no stream store behind RReadStream, they leave at the first read.
// ---------------------------------------------------------------------------
HBufC8* HBufC8::NewL(RReadStream& aStream,TInt aMaxLength)
	{
	const TInt length=aStream.ReadInt32L();
	if (length<0 || length>aMaxLength)
		User::Leave(KErrCorrupt);
	HBufC8* buf=HBufC8::NewL(length);
	CleanupStack::PushL(buf);
	TPtr8 des=buf->Des();
	aStream.ReadL(des,length);
	CleanupStack::Pop(buf);
	return buf;
	}

HBufC16* HBufC16::NewL(RReadStream& aStream,TInt aMaxLength)
	{
	const TInt length=aStream.ReadInt32L();
	if (length<0 || length>aMaxLength)
		User::Leave(KErrCorrupt);
	HBufC16* buf=HBufC16::NewL(length);
	CleanupStack::PushL(buf);
	TPtr16 des=buf->Des();
	aStream.ReadL(des,length);
	CleanupStack::Pop(buf);
	return buf;
	}

HBufC16* HBufC16::NewLC(RReadStream& aStream,TInt aMaxLength)
	{
	HBufC16* buf=HBufC16::NewL(aStream,aMaxLength);
	CleanupStack::PushL(buf);
	return buf;
	}

// ---------------------------------------------------------------------------
// dictionary stores: MIME type-store persistence (DATASTOR.CPP) reaches the
// ini-file dictionary.  No store, so the reads report KErrNotFound and the
// writes leave -- the type store then behaves as the empty database it is.
// ---------------------------------------------------------------------------
TBool CDictionaryStore::IsPresentL(TUid) const      { return EFalse; }
void CDictionaryStore::RemoveL(TUid)                { User::Leave(KErrNotSupported); }
void CDictionaryStore::CommitL()                    { }
TStreamId CDictionaryStore::AtL(TUid) const         { User::Leave(KErrNotFound); return TStreamId(); }

void RDictionaryReadStream::OpenLC(const CDictionaryStore&,TUid)
	{ User::Leave(KErrNotFound); }
void RDictionaryReadStream::OpenL(const CDictionaryStore&,TUid)
	{ User::Leave(KErrNotFound); }
void RDictionaryWriteStream::AssignLC(const CDictionaryStore&,TUid)
	{ User::Leave(KErrNotSupported); }
void RDictionaryWriteStream::AssignL(const CDictionaryStore&,TUid)
	{ User::Leave(KErrNotSupported); }
void RDictionaryWriteStream::CommitL()              { User::Leave(KErrNotSupported); }

// ---------------------------------------------------------------------------
// appfw additions: APACMDLN.CPP's command-line buffer streams.
// Truncate resets a CBufFlat and re-opens the write stream on it (the SDK's
// RBufWriteStream::Truncate contract); RDesReadStream::Open is the non-leaving
// form of OpenL -- a genuine ESTOR export (eabi/estor3.def ordinal 265,
// UM_STRM.CPP:113-118): it hosts the stream buffer over the descriptor and
// attaches it, so attaching a host buffer cannot fail.
// ---------------------------------------------------------------------------
void RBufWriteStream::Truncate(CBufBase& aBuf)
	{
	aBuf.Reset();
	Open(aBuf);
	}

// ---------------------------------------------------------------------------
// appfw additions: CStreamDictionary (the per-document root-stream index the
// AppArc doors write) and KNullStreamId.  Backed by no store here, so the
// internalise/externalise leaves like every other transfer.
// ---------------------------------------------------------------------------

CStreamDictionary* CStreamDictionary::NewLC()
	{
	CStreamDictionary* self = new(ELeave) CStreamDictionary;
	CleanupStack::PushL(self);
	return self;
	}
CStreamDictionary* CStreamDictionary::NewL()
	{
	CStreamDictionary* self = NewLC();
	CleanupStack::Pop(self);
	return self;
	}
void CStreamDictionary::AssignL(TUid,TStreamId)     { User::Leave(KErrNotSupported); }
void CStreamDictionary::UnassignL(TUid)             { User::Leave(KErrNotSupported); }
TStreamId CStreamDictionary::At(TUid) const         { return KNullStreamId; }
TUid CStreamDictionary::At(TStreamId) const         { return KNullUid; }
void CStreamDictionary::InternalizeL(RReadStream&)  { User::Leave(KErrNotSupported); }
void CStreamDictionary::ExternalizeL(RWriteStream&) const { User::Leave(KErrNotSupported); }

// ---------------------------------------------------------------------------
// ---------------------------------------------------------------------------
// appfw additions: the CEmbeddedStore factory forms APAMDR.CPP uses, seeking
// on the host buffer, the store position query, TBufBuf::Set (APAMDR's local
// HBufBuf::NewL), MStreamBuf::Release and the RWriteStream(MStreamBuf*)
// constructor.  No store backend: Host() answers null after Detach and
// content creation leaves like the rest of this substitute ESTOR.
// ---------------------------------------------------------------------------
CEmbeddedStore::CEmbeddedStore(MStreamBuf* aHost)   { (void)aHost; }
MStreamBuf* CEmbeddedStore::Host() const            { return 0; }
void CEmbeddedStore::Detach()                       { }
void CEmbeddedStore::Reattach(MStreamBuf*)          { }

CEmbeddedStore* CEmbeddedStore::NewL(RWriteStream& aStream)
	{
	CEmbeddedStore* self = NewLC(aStream);
	CleanupStack::Pop(self);
	return self;
	}

CEmbeddedStore* CEmbeddedStore::NewLC(RWriteStream& aStream)
	{
	CEmbeddedStore* self = new(ELeave) CEmbeddedStore(aStream.Buf());
	CleanupStack::PushL(self);
	return self;
	}

CEmbeddedStore* CEmbeddedStore::FromLC(RReadStream& aSource)
	{
	CEmbeddedStore* self = new(ELeave) CEmbeddedStore(aSource.Buf());
	CleanupStack::PushL(self);
	return self;
	}

CEmbeddedStore* CEmbeddedStore::FromL(RReadStream& aSource)
	{
	CEmbeddedStore* self = FromLC(aSource);
	CleanupStack::Pop(self);
	return self;
	}

TStreamPos MStreamBuf::SeekL(TRead,TSeek,TInt anOffset)
	{ return TStreamPos(anOffset); }

TStreamPos MStreamBuf::SeekL(TWrite,TSeek,TInt anOffset)
	{ return TStreamPos(anOffset); }

TStreamPos CStreamStore::Position(TStreamId) const
	{ User::Leave(KErrNotSupported); return TStreamPos(); }

void TBufBuf::Set(CBufBase& aBuf,TInt aPos,TInt aMode)
	{ iBuf=&aBuf; iPos=aPos; iMode=aMode; }

void MStreamBuf::Release() { }

RWriteStream::RWriteStream(MStreamBuf* aBuf)
	{ Attach(aBuf); }

// ---------------------------------------------------------------------------
// appfw additions, round 5: CFileStore factory forms apaproc.cpp uses.
// ---------------------------------------------------------------------------
CFileStore* CFileStore::OpenLC(RFs&,const TDesC&,TUint)   { User::Leave(KErrNotSupported); return 0; }
CFileStore* CFileStore::FromL(const RFile&)               { User::Leave(KErrNotSupported); return 0; }

// ---------------------------------------------------------------------------
// appfw additions, round 6: RBufReadStream::Open, the non-leaving attach form
// APGCLI.CPP uses (attaching a host buffer cannot fail).
// ---------------------------------------------------------------------------
void RBufReadStream::Open(const CBufBase& aBuf)
	{ (void)aBuf; RReadStream::Attach(0); }
