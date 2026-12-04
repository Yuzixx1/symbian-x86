// estor_badesca_stubs.cpp -- fail-closed link-only bodies for the genuinely
// absent ESTOR (stream store) and BAFL (descriptor arrays) surfaces the
// unmodified genuine cautils sources call.
//
// Absent components: ESTOR (s32strm/s32std/s32mem) and BAFL (badesca).  Their
// sources are in neither kernelhwsrv/ nor any upstream clone in this
// workspace (verified by find: no estoru.def / baflu.def exists), so the
// substitute headers in genuine/cautils/imports/inc declare the subset the
// nine genuine cautils sources use and this unit gives it bodies.
//
// ESTOR: there is no stream buffer behind these classes (MStreamBuf belongs
// to ESTOR), so every transfer leaves with KErrNotSupported instead of
// silently returning garbage.  Serialisation-dependent paths
// (MenuUtils::MarshalDataL, CCaInnerEntry/Query/NotifierFilter
// ExternalizeL/InternalizeL bodies) are therefore unavailable until ESTOR is
// ported -- reported, never fabricated.
//
// BAFL: same stance as genuine/uikon -- a structurally valid descriptor
// array that stores nothing until BAFL is ported: MdcaCount()/Count()
// return 0, Reset() is a no-op, every storing/reading member leaves.
#include <s32std.h>
#include <s32strm.h>
#include <badesca.h>
#include <e32std.h>
#include <e32base.h>

// ---------------------------------------------------------------------------
// stream bookkeeping (ESTOR substitute)
// ---------------------------------------------------------------------------
MStreamBuf::~MStreamBuf() {}
void MStreamBuf::PushL() { User::Leave(KErrNotSupported); }

RReadStream::RReadStream() : iBuf(0) {}
RReadStream::RReadStream(MStreamBuf* aBuf) : iBuf(aBuf) {}
RWriteStream::RWriteStream() : iBuf(0) {}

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
void RWriteStream::WriteL(const TDesC16&,TInt) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteInt8L(TInt8) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteUint8L(TUint8) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteInt16L(TInt16) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteUint16L(TUint16) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteInt32L(TInt32) { User::Leave(KErrNotSupported); }
void RWriteStream::WriteUint32L(TUint32) { User::Leave(KErrNotSupported); }
TInt RWriteStream::PushL() { User::Leave(KErrNotSupported); return KErrNone; }
void RWriteStream::Pop() { User::Leave(KErrNotSupported); }
void RWriteStream::CommitL() { User::Leave(KErrNotSupported); }

void TStreamId::InternalizeL(RReadStream& aStream)
	{ iId=aStream.ReadUint32L(); }
void TStreamId::ExternalizeL(RWriteStream& aStream) const
	{ aStream.WriteUint32L(iId); }

RDesReadStream::RDesReadStream() {}
RDesReadStream::RDesReadStream(const TDesC8&) { User::Leave(KErrNotSupported); }
void RDesReadStream::OpenL(const TDesC8&) { User::Leave(KErrNotSupported); }
void RDesReadStream::Close() {}

RDesWriteStream::RDesWriteStream() {}
RDesWriteStream::RDesWriteStream(TDes8&) { User::Leave(KErrNotSupported); }
void RDesWriteStream::OpenL(TDes8&) { User::Leave(KErrNotSupported); }
void RDesWriteStream::Close() {}
void RDesWriteStream::CommitL() { User::Leave(KErrNotSupported); }

RBufWriteStream::RBufWriteStream() {}
RBufWriteStream::RBufWriteStream(CBufBase&) { User::Leave(KErrNotSupported); }
void RBufWriteStream::OpenL(CBufBase&) { User::Leave(KErrNotSupported); }
void RBufWriteStream::CommitL() { User::Leave(KErrNotSupported); }
void RBufWriteStream::Close() {}

// ---------------------------------------------------------------------------
// descriptor arrays (BAFL substitute)
// ---------------------------------------------------------------------------
CDesC16Array::CDesC16Array() {}
void CDesC16Array::AppendL(const TDesC16&) { User::Leave(KErrNotSupported); }
void CDesC16Array::AppendL(const CDesC16Array&) { User::Leave(KErrNotSupported); }
void CDesC16Array::InsertL(TInt, const TDesC16&) { User::Leave(KErrNotSupported); }
void CDesC16Array::Delete(TInt, TInt) { User::Leave(KErrNotSupported); }
void CDesC16Array::Delete(TInt) { User::Leave(KErrNotSupported); }
void CDesC16Array::Reset() {}
void CDesC16Array::AssignL(const CDesC16Array*) { User::Leave(KErrNotSupported); }
void CDesC16Array::CopyL(const CDesC16Array&) { User::Leave(KErrNotSupported); }
TInt CDesC16Array::Count() const { return 0; }
TInt CDesC16Array::Find(const TDesC16&, TInt&) const { return KErrNotSupported; }
TInt CDesC16Array::FindIsq(const TDesC16&, TInt&) const { return KErrNotSupported; }
void CDesC16Array::Sort(TBool) { User::Leave(KErrNotSupported); }
void CDesC16Array::ExternalizeL(RWriteStream&) const { User::Leave(KErrNotSupported); }
void CDesC16Array::InternalizeL(RReadStream&) { User::Leave(KErrNotSupported); }
TInt CDesC16Array::MdcaCount() const { return 0; }
TPtrC16 CDesC16Array::MdcaPoint(TInt) const
	{ User::Leave(KErrNotSupported); return TPtrC16(); }

CDesC16ArrayFlat::CDesC16ArrayFlat(TInt) {}
CDesC16ArrayFlat* CDesC16ArrayFlat::NewL(TInt)
	{ User::Leave(KErrNotSupported); return 0; }
CDesC16ArrayFlat* CDesC16ArrayFlat::NewLC(TInt)
	{ User::Leave(KErrNotSupported); return 0; }

CDesC16ArraySeg::CDesC16ArraySeg(TInt) {}
CDesC16ArraySeg* CDesC16ArraySeg::NewL(TInt)
	{ User::Leave(KErrNotSupported); return 0; }
CDesC16ArraySeg* CDesC16ArraySeg::NewLC(TInt)
	{ User::Leave(KErrNotSupported); return 0; }

CDesC8Array::CDesC8Array() {}
void CDesC8Array::AppendL(const TDesC8&) { User::Leave(KErrNotSupported); }
void CDesC8Array::InsertL(TInt, const TDesC8&) { User::Leave(KErrNotSupported); }
void CDesC8Array::Delete(TInt) { User::Leave(KErrNotSupported); }
void CDesC8Array::Reset() {}
TInt CDesC8Array::Count() const { return 0; }
TInt CDesC8Array::Find(const TDesC8&, TInt&) const { return KErrNotSupported; }
TInt CDesC8Array::MdcaCount() const { return 0; }
TPtrC8 CDesC8Array::MdcaPoint(TInt) const
	{ User::Leave(KErrNotSupported); return TPtrC8(); }

CDesC8ArrayFlat::CDesC8ArrayFlat(TInt) {}
CDesC8ArrayFlat* CDesC8ArrayFlat::NewL(TInt)
	{ User::Leave(KErrNotSupported); return 0; }
CDesC8ArrayFlat* CDesC8ArrayFlat::NewLC(TInt)
	{ User::Leave(KErrNotSupported); return 0; }
