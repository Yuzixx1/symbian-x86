// stream_shims.cpp -- in-memory stream implementation for the genuine
// window-server images (WSERV.E32 / WS32.DLL).
//
// ESTOR (which owns RReadStream/RWriteStream/RBufWriteStream in a real E32
// device) is not part of this source tree, but genuine WSERV/WS32 code
// serialises window-server commands through it: nonnga/SERVER/gc.cpp
// (CWsGc::ExternalizeL over an RBufWriteStream and MStreamBuf::TellL),
// nonnga/CLIENT/WSGRAPHIC.CPP (RDesReadStream over a command message) and
// w32comm.cpp.  The declarations are this port's own (see imports/inc/
// s32strm.h); this file is their implementation.
//
// It is deliberately small and honest about what it is:
//   * buffers are descriptors (TDesReadBuf/TDesWriteBuf) or the GENUINE
//     CBufBase (CBufStreamBuf -- CBufBase::Write/InsertL/ExpandL/ResizeL are
//     EUSER exports, so the dynamic buffer underneath is the real object);
//   * the wire format for descriptors is the one this header documents: a
//     32-bit byte count followed by the bytes, identically on both sides;
//   * nothing here fabricates a store, a file or a stream id -- there is no
//     ESTOR in this tree to persist to.
//
// [PH27] MStreamBuf now carries the GENUINE virtual interface (see the
// header): genuine ESTOR.DLL code -- imported by bitgdi/gdi -- dispatches
// DoReadL(TAny*,TInt) at vtable slot 2 and DoWriteL(const TAny*,TInt) at
// slot 5 on buffers THIS file constructs, so the slot order here is ABI,
// not style.  The defaults below leave KErrNotSupported for the
// capabilities these buffers do not have, exactly like the genuine
// MStreamBuf defaults in USTRM/US_STRM.CPP.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>
#include "s32strm.h"

namespace
	{
	void CopyBytes(TAny* aDst, const TAny* aSrc, TInt aLength)
		{
		volatile TUint8* dst = (volatile TUint8*)aDst;
		volatile const TUint8* src = (volatile const TUint8*)aSrc;
		for (TInt i = 0; i < aLength; ++i)
			dst[i] = src[i];
		}

	// Reads exactly aLength bytes or leaves with KErrEof, so a truncated
	// message can never be silently accepted as a shorter one.
	void ReadExactL(RReadStream& aStream, TAny* aPtr, TInt aLength)
		{
		if (aStream.ReadL(aPtr, aLength) != aLength)
			User::Leave(KErrEof);
		}
	}

// --- MStreamBuf: genuine defaults (US_STRM.CPP shape) ----------------------
void MStreamBuf::DoRelease()
	{
	}

void MStreamBuf::DoSynchL()
	{
	}

TInt MStreamBuf::DoReadL(TAny*, TInt)
	{
	User::Leave(KErrNotSupported);
	return 0;
	}

TInt MStreamBuf::DoReadL(TDes8&, TInt, TRequestStatus&)
	{
	User::Leave(KErrNotSupported);
	return 0;
	}

TStreamTransfer MStreamBuf::DoReadL(MStreamInput&, TStreamTransfer)
	{
	User::Leave(KErrNotSupported);
	return TStreamTransfer(0);
	}

void MStreamBuf::DoWriteL(const TAny*, TInt)
	{
	User::Leave(KErrNotSupported);
	}

TInt MStreamBuf::DoWriteL(const TDesC8&, TInt, TRequestStatus&)
	{
	User::Leave(KErrNotSupported);
	return 0;
	}

TStreamTransfer MStreamBuf::DoWriteL(MStreamOutput&, TStreamTransfer)
	{
	User::Leave(KErrNotSupported);
	return TStreamTransfer(0);
	}

TStreamPos MStreamBuf::DoSeekL(TMark, TStreamLocation, TInt)
	{
	User::Leave(KErrNotSupported);
	return TStreamPos(0);
	}

// --- descriptor buffers ----------------------------------------------------
TInt TDesReadBuf::DoReadL(TAny* aPtr, TInt aLength)
	{
	if (!iDes)
		return 0;
	TInt available = iDes->Length() - iPos;
	if (available <= 0)
		return 0;
	TInt n = aLength < available ? aLength : available;
	CopyBytes(aPtr, iDes->Ptr() + iPos, n);
	iPos += n;
	return n;
	}

TStreamPos TDesReadBuf::DoSeekL(TMark, TStreamLocation aLocation, TInt anOffset)
	{
	if (!iDes)
		return TStreamPos(0);
	switch (aLocation)
		{
	case EStreamEnd:
		iPos = iDes->Length() + anOffset;
		break;
	case EStreamMark:
		iPos += anOffset;
		break;
	default:
		iPos = anOffset;
		break;
		}
	return TStreamPos(iPos);
	}

void TDesWriteBuf::DoWriteL(const TAny* aPtr, TInt aLength)
	{
	if (!iDes || aLength <= 0)
		return;
	if (iPos + aLength > iDes->MaxLength())
		User::Leave(KErrOverflow);
	// TUint8*: TDes8::Ptr() is the const overload on this header set, and the
	// descriptor is the stream's own writable buffer (RBufWriteStream/OpenL
	// took a TDes8&).
	TUint8* dst = const_cast<TUint8*>((const TUint8*)iDes->Ptr());
	CopyBytes(dst + iPos, aPtr, aLength);
	iPos += aLength;
	if (iPos > iDes->Length())
		iDes->SetLength(iPos);
	}

TStreamPos TDesWriteBuf::DoSeekL(TMark, TStreamLocation aLocation, TInt anOffset)
	{
	if (!iDes)
		return TStreamPos(0);
	switch (aLocation)
		{
	case EStreamEnd:
		iPos = iDes->Length() + anOffset;
		break;
	case EStreamMark:
		iPos += anOffset;
		break;
	default:
		iPos = anOffset;
		break;
		}
	return TStreamPos(iPos);
	}

// --- CBufBase buffer -------------------------------------------------------
TInt CBufStreamBuf::DoReadL(TAny* aPtr, TInt aLength)
	{
	if (!iBuf)
		return 0;
	TInt available = iBuf->Size() - iPos;
	if (available <= 0)
		return 0;
	TInt n = aLength < available ? aLength : available;
	iBuf->Read(iPos, aPtr, n);
	iPos += n;
	return n;
	}

void CBufStreamBuf::DoWriteL(const TAny* aPtr, TInt aLength)
	{
	if (!iBuf || aLength <= 0)
		return;
	// The read stream takes a const buffer; a write stream needs the mutable
	// one it was opened with (RBufWriteStream::Open took CBufBase&).
	CBufBase* buf = const_cast<CBufBase*>(iBuf);
	if (iPos + aLength > buf->Size())
		buf->ExpandL(iPos, iPos + aLength - buf->Size());
	buf->Write(iPos, aPtr, aLength);
	iPos += aLength;
	}

TStreamPos CBufStreamBuf::DoSeekL(TMark, TStreamLocation aLocation, TInt anOffset)
	{
	if (!iBuf)
		return TStreamPos(0);
	switch (aLocation)
		{
	case EStreamEnd:
		iPos = iBuf->Size() + anOffset;
		break;
	case EStreamMark:
		iPos += anOffset;
		break;
	default:
		iPos = anOffset;
		break;
		}
	return TStreamPos(iPos);
	}

// --- RReadStream -----------------------------------------------------------
RReadStream::RReadStream() : iBuf(0), iPushed(0), iHasPushed(EFalse)
	{
	}

RReadStream::RReadStream(MStreamBuf* aBuf)
	: iBuf(aBuf), iPushed(0), iHasPushed(EFalse)
	{
	}

TInt RReadStream::ReadL(TAny* aPtr, TInt aLength)
	{
	// Raw form: returns the byte count actually read (may be short at EOF);
	// the typed readers below go through ReadExactL, which leaves on a short
	// read instead of accepting a truncated message.
	return iBuf ? iBuf->ReadL(aPtr, aLength) : 0;
	}

TInt8 RReadStream::ReadInt8L()
	{
	TInt8 value;
	ReadExactL(*this, &value, sizeof(value));
	return value;
	}

TUint8 RReadStream::ReadUint8L()
	{
	TUint8 value;
	ReadExactL(*this, &value, sizeof(value));
	return value;
	}

TInt16 RReadStream::ReadInt16L()
	{
	TInt16 value;
	ReadExactL(*this, &value, sizeof(value));
	return value;
	}

TUint16 RReadStream::ReadUint16L()
	{
	TUint16 value;
	ReadExactL(*this, &value, sizeof(value));
	return value;
	}

TInt32 RReadStream::ReadInt32L()
	{
	TInt32 value;
	ReadExactL(*this, &value, sizeof(value));
	return value;
	}

TUint32 RReadStream::ReadUint32L()
	{
	TUint32 value;
	ReadExactL(*this, &value, sizeof(value));
	return value;
	}

void RReadStream::ReadL(TDes8& aDes, TInt aLength)
	{
	TInt32 count = ReadInt32L();
	if (count < 0 || count > aLength || count > aDes.MaxLength())
		User::Leave(KErrOverflow);
	if (count)
		ReadExactL(*this, (TAny*)aDes.Ptr(), count);
	aDes.SetLength(count);
	}

void RReadStream::ReadL(TDes8& aDes)
	{
	ReadL(aDes, aDes.MaxLength());
	}

void RReadStream::ReadL(TDes16& aDes, TInt aLength)
	{
	TInt32 bytes = ReadInt32L();
	if (bytes < 0 || bytes > aLength * 2 || bytes > aDes.MaxLength() * 2)
		User::Leave(KErrOverflow);
	if (bytes)
		ReadExactL(*this, (TAny*)aDes.Ptr(), bytes);
	aDes.SetLength(bytes / 2);
	}

void RReadStream::ReadL(TDes16& aDes)
	{
	ReadL(aDes, aDes.MaxLength());
	}

TInt RReadStream::PushL()
	{
	if (iBuf)
		iPushed = iBuf->TellL(MStreamBuf::ERead);
	iHasPushed = ETrue;
	return KErrNone;
	}

TInt RReadStream::PushL(const TDesC8&)
	{
	// The SDK form that re-reads a copy of previous data has no reader in the
	// window-server sources; refuse it rather than pretend.
	return KErrNotSupported;
	}

void RReadStream::Pop()
	{
	if (iBuf && iHasPushed)
		{
		iBuf->SeekL(MStreamBuf::ERead, iPushed);
		iHasPushed = EFalse;
		}
	}

// --- RWriteStream ----------------------------------------------------------
RWriteStream::RWriteStream() : iBuf(0), iPushed(0), iHasPushed(EFalse)
	{
	}

void RWriteStream::WriteL(const TAny* aPtr, TInt aLength)
	{
	if (iBuf)
		iBuf->WriteL(aPtr, aLength);
	}

void RWriteStream::WriteInt8L(TInt8 aValue)
	{
	WriteL(&aValue, sizeof(aValue));
	}

void RWriteStream::WriteUint8L(TUint8 aValue)
	{
	WriteL(&aValue, sizeof(aValue));
	}

void RWriteStream::WriteInt16L(TInt16 aValue)
	{
	WriteL(&aValue, sizeof(aValue));
	}

void RWriteStream::WriteUint16L(TUint16 aValue)
	{
	WriteL(&aValue, sizeof(aValue));
	}

void RWriteStream::WriteInt32L(TInt32 aValue)
	{
	WriteL(&aValue, sizeof(aValue));
	}

void RWriteStream::WriteUint32L(TUint32 aValue)
	{
	WriteL(&aValue, sizeof(aValue));
	}

void RWriteStream::WriteL(const TDesC8& aDes, TInt aLength)
	{
	WriteInt32L(aLength);
	if (aLength)
		WriteL(aDes.Ptr(), aLength);
	}

void RWriteStream::WriteL(const TDesC8& aDes)
	{
	WriteL(aDes, aDes.Length());
	}

void RWriteStream::WriteL(const TDesC16& aDes)
	{
	WriteInt32L(aDes.Length() * 2);
	if (aDes.Length())
		WriteL(aDes.Ptr(), aDes.Length() * 2);
	}

TInt RWriteStream::PushL()
	{
	if (iBuf)
		iPushed = iBuf->TellL(MStreamBuf::EWrite);
	iHasPushed = ETrue;
	return KErrNone;
	}

void RWriteStream::Pop()
	{
	if (iBuf && iHasPushed)
		{
		iBuf->SeekL(MStreamBuf::EWrite, iPushed);
		iHasPushed = EFalse;
		}
	}

void RWriteStream::CommitL()
	{
	// A descriptor/CBufBase sink has nothing to flush: the bytes are already in
	// the caller's buffer.  (The real ESTOR CommitL ends a lazy-write segment.)
	}

// --- descriptor streams ----------------------------------------------------
RDesReadStream::RDesReadStream()
	{
	Attach(&iStorage);
	}

RDesReadStream::RDesReadStream(const TDesC8& aDes)
	{
	iStorage.Open(aDes);
	Attach(&iStorage);
	}

void RDesReadStream::OpenL(const TDesC8& aDes)
	{
	iStorage.Open(aDes);
	Attach(&iStorage);
	}

void RDesReadStream::Close()
	{
	Attach(0);
	}

RDesWriteStream::RDesWriteStream()
	{
	Attach(&iStorage);
	}

RDesWriteStream::RDesWriteStream(TDes8& aDes)
	{
	iStorage.Open(aDes);
	Attach(&iStorage);
	}

void RDesWriteStream::OpenL(TDes8& aDes)
	{
	iStorage.Open(aDes);
	Attach(&iStorage);
	}

void RDesWriteStream::Close()
	{
	Attach(0);
	}

void RDesWriteStream::CommitL()
	{
	}

// --- buffer streams --------------------------------------------------------
RBufWriteStream::RBufWriteStream()
	{
	Attach(&iStorage);
	}

RBufWriteStream::RBufWriteStream(CBufBase& aBuffer, TInt aStartPos)
	{
	Open(aBuffer, aStartPos);
	}

void RBufWriteStream::Open(CBufBase& aBuffer, TInt aStartPos)
	{
	iStorage.Open(aBuffer, aStartPos);
	Attach(&iStorage);
	}

void RBufWriteStream::Close()
	{
	Attach(0);
	}

void RBufWriteStream::CommitL()
	{
	}

RBufReadStream::RBufReadStream()
	{
	Attach(&iStorage);
	}

RBufReadStream::RBufReadStream(const CBufBase& aBuffer, TInt aStartPos)
	{
	Open(aBuffer, aStartPos);
	}

void RBufReadStream::Open(const CBufBase& aBuffer, TInt aStartPos)
	{
	iStorage.Open(aBuffer, aStartPos);
	Attach(&iStorage);
	}

void RBufReadStream::Close()
	{
	Attach(0);
	}
