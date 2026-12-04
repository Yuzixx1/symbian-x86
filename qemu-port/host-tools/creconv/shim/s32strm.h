// Host shim for Symbian s32strm.h — RWriteStream/RReadStream.
// Binary formats follow the genuine estor semantics: little-endian
// fixed-width integers, TReal as IEEE double (8 bytes), descriptors as
// 32-bit length followed by content. Classes providing ExternalizeL /
// InternalizeL are externalized through the templated stream operators.
#ifndef __S32STRM_H_SHIM__
#define __S32STRM_H_SHIM__

#include "e32std.h"

class RWriteStream
	{
public:
	RWriteStream() {}
	virtual ~RWriteStream() {}
	virtual void WriteL(const TUint8* aPtr, TInt aLength) = 0;
	void WriteInt8L(TInt8 aValue) { WriteL((const TUint8*)&aValue, 1); }
	void WriteUint8L(TUint8 aValue) { WriteL(&aValue, 1); }
	void WriteInt16L(TInt16 aValue) { WriteL((const TUint8*)&aValue, 2); }
	void WriteUint16L(TUint16 aValue) { WriteL((const TUint8*)&aValue, 2); }
	void WriteInt32L(TInt32 aValue) { WriteL((const TUint8*)&aValue, 4); }
	void WriteUint32L(TUint32 aValue) { WriteL((const TUint8*)&aValue, 4); }
	void WriteInt64L(TInt64 aValue) { WriteL((const TUint8*)&aValue, 8); }
	void WriteUint64L(TUint64 aValue) { WriteL((const TUint8*)&aValue, 8); }
	void WriteReal32L(TReal32 aValue) { WriteL((const TUint8*)&aValue, 4); }
	void WriteReal64L(TReal64 aValue) { WriteL((const TUint8*)&aValue, 8); }
	void WriteL(const TDesC8& aDes)
		{
		WriteInt32L(aDes.Length());
		if (aDes.Length() > 0)
			WriteL(aDes.Ptr(), aDes.Length());
		}
	void WriteL(const TDesC16& aDes)
		{
		WriteInt32L(aDes.Length());
		if (aDes.Size() > 0)
			WriteL((const TUint8*)aDes.Ptr(), aDes.Size());
		}
	void CommitL() {}
	void Release() { delete this; }
	};

class RReadStream
	{
public:
	RReadStream() {}
	virtual ~RReadStream() {}
	virtual void ReadL(TUint8* aPtr, TInt aLength) = 0;
	TInt8 ReadInt8L() { TInt8 v; ReadL((TUint8*)&v, 1); return v; }
	TUint8 ReadUint8L() { TUint8 v; ReadL(&v, 1); return v; }
	TInt16 ReadInt16L() { TInt16 v; ReadL((TUint8*)&v, 2); return v; }
	TUint16 ReadUint16L() { TUint16 v; ReadL((TUint8*)&v, 2); return v; }
	TInt32 ReadInt32L() { TInt32 v; ReadL((TUint8*)&v, 4); return v; }
	TUint32 ReadUint32L() { TUint32 v; ReadL((TUint8*)&v, 4); return v; }
	TInt64 ReadInt64L() { TInt64 v; ReadL((TUint8*)&v, 8); return v; }
	TUint64 ReadUint64L() { TUint64 v; ReadL((TUint8*)&v, 8); return v; }
	TReal32 ReadReal32L() { TReal32 v; ReadL((TUint8*)&v, 4); return v; }
	TReal64 ReadReal64L() { TReal64 v; ReadL((TUint8*)&v, 8); return v; }
	void ReadL(TDes8& aDes)
		{
		TInt32 len = ReadInt32L();
		if (len > aDes.MaxLength())
			User::Leave(KErrCorrupt);
		if (len > 0)
			ReadL(aDes.Ptr(), len);
		aDes.SetLength(len);
		}
	void Release() { delete this; }
	};

// ---- externalization of primitives ----
inline RWriteStream& operator<<(RWriteStream& aStream, TInt8 aValue) { aStream.WriteInt8L(aValue); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, TUint8 aValue) { aStream.WriteUint8L(aValue); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, TInt16 aValue) { aStream.WriteInt16L(aValue); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, TUint16 aValue) { aStream.WriteUint16L(aValue); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, TInt32 aValue) { aStream.WriteInt32L(aValue); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, TUint32 aValue) { aStream.WriteUint32L(aValue); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, TInt64 aValue) { aStream.WriteInt64L(aValue); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, TUint64 aValue) { aStream.WriteUint64L(aValue); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, TReal aValue) { aStream.WriteReal64L(aValue); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, const TDesC8& aDes) { aStream.WriteL(aDes); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, const TDesC16& aDes) { aStream.WriteL(aDes); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream, TUid aUid) { aStream.WriteInt32L((TInt32)aUid.iUid); return aStream; }

// ---- internalization of primitives ----
inline RReadStream& operator>>(RReadStream& aStream, TInt8& aValue) { aValue = aStream.ReadInt8L(); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream, TUint8& aValue) { aValue = aStream.ReadUint8L(); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream, TInt16& aValue) { aValue = aStream.ReadInt16L(); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream, TUint16& aValue) { aValue = aStream.ReadUint16L(); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream, TInt32& aValue) { aValue = aStream.ReadInt32L(); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream, TUint32& aValue) { aValue = aStream.ReadUint32L(); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream, TInt64& aValue) { aValue = aStream.ReadInt64L(); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream, TUint64& aValue) { aValue = aStream.ReadUint64L(); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream, TReal& aValue) { aValue = aStream.ReadReal64L(); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream, TUid& aUid) { aUid.iUid = (TUint32)aStream.ReadInt32L(); return aStream; }

// ---- classes with ExternalizeL/InternalizeL ----
// (SFINAE-constrained so descriptor subtypes pick the descriptor overloads)
template <class T>
inline auto operator<<(RWriteStream& aStream, const T& aValue) -> decltype(aValue.ExternalizeL(aStream), aStream)
	{
	aValue.ExternalizeL(aStream);
	return aStream;
	}
template <class T>
inline auto operator>>(RReadStream& aStream, T& aValue) -> decltype(aValue.InternalizeL(aStream), aStream)
	{
	aValue.InternalizeL(aStream);
	return aStream;
	}

// ---- HBufC stream factories (genuine s32strm.h member extensions) ----
inline HBufC8* HBufC8::NewL(RReadStream& aStream, TInt aMaxLength)
	{
	TInt32 len = aStream.ReadInt32L();
	if (len < 0 || len > aMaxLength)
		User::Leave(KErrCorrupt);
	HBufC8* buf = new (ELeave) HBufC8(len);
	if (len > 0)
		{
		aStream.ReadL(buf->iData, len);
		buf->iLength = len;
		}
	return buf;
	}
inline HBufC8* HBufC8::NewLC(RReadStream& aStream, TInt aMaxLength)
	{
	HBufC8* buf = NewL(aStream, aMaxLength);
	::ShimCleanupPushL(buf);
	return buf;
	}

#endif // __S32STRM_H_SHIM__
