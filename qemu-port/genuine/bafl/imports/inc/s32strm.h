// s32strm.h -- SUBSTITUTE header for the Symbian SDK header of the same name.
//
// The public E32 stream headers (s32strm.h, s32std.h, s32file.h, s32mem.h,
// estor.h) are NOT part of this source tree: kernelhwsrv/ ships the kernel and
// EUSER user-side headers only, and oss.FCL.sf.os.graphics ships the OS
// components (gdi/bitgdi/fbs) that merely *include* them.  Genuine sgdi/sbit/
// sfbs sources include them through <gdi.h>/<bitstd.h>/<fbs.h> and call a
// small subset of the stream API.
//
// This file declares exactly that subset so the unmodified genuine sources
// compile.  The implementations live in genuine/bafl/imports/estor_stub.cpp
// (link-only stubs: gdi/bitgdi/fbscli are built here without the real ESTOR
// stream store, which is not in this tree).
//
// Nothing in this header may shadow a header that really exists in the tree.
#ifndef __S32STRM_H_STUB__
#define __S32STRM_H_STUB__

#include <e32std.h>
#include <e32cmn.h>
#include <e32base.h>

/** Identifier of a stream inside a store. */
class RReadStream;
class RWriteStream;

class TStreamId
	{
public:
	constexpr TStreamId() : iId(0) {}
	constexpr TStreamId(TUint32 aId) : iId(aId) {}
	TBool operator==(const TStreamId& aId) const { return iId==aId.iId; }
	TBool operator!=(const TStreamId& aId) const { return iId!=aId.iId; }
	TUint32 Value() const { return iId; }
	void InternalizeL(RReadStream& aStream);
	void ExternalizeL(RWriteStream& aStream) const;
public:
	TUint32 iId;
	};

/** Stream buffer base (ESTOR).  Only its existence and PushL() are needed. */
class MStreamBuf
	{
public:
	virtual ~MStreamBuf();
	IMPORT_C void PushL();
	};

/** Read-side stream interface used by the genuine serialisation code. */
class RReadStream
	{
public:
	IMPORT_C RReadStream();
	IMPORT_C RReadStream(MStreamBuf* aBuf);
	void Attach(MStreamBuf* aBuf) { iBuf=aBuf; }
	MStreamBuf* Buf() const { return iBuf; }
	IMPORT_C TInt8 ReadInt8L();
	IMPORT_C TUint8 ReadUint8L();
	IMPORT_C TInt16 ReadInt16L();
	IMPORT_C TUint16 ReadUint16L();
	IMPORT_C TInt32 ReadInt32L();
	IMPORT_C TUint32 ReadUint32L();
	IMPORT_C void ReadL(TDes8& aDes);
	IMPORT_C void ReadL(TDes8& aDes,TInt aLength);
	IMPORT_C void ReadL(TDes16& aDes);
	IMPORT_C void ReadL(TDes16& aDes,TInt aLength);
	IMPORT_C TInt PushL(const TDesC8& aDes);
	IMPORT_C void Pop();
	IMPORT_C TInt ReadL(TAny* aPtr,TInt aLength);
	IMPORT_C TReal64 ReadReal64L();
private:
	MStreamBuf* iBuf;
	};

/** Write-side stream interface used by the genuine serialisation code. */
class RWriteStream
	{
public:
	IMPORT_C RWriteStream();
	void Attach(MStreamBuf* aBuf) { iBuf=aBuf; }
	MStreamBuf* Buf() const { return iBuf; }
	IMPORT_C void WriteInt8L(TInt8 aValue);
	IMPORT_C void WriteUint8L(TUint8 aValue);
	IMPORT_C void WriteInt16L(TInt16 aValue);
	IMPORT_C void WriteUint16L(TUint16 aValue);
	IMPORT_C void WriteInt32L(TInt32 aValue);
	IMPORT_C void WriteUint32L(TUint32 aValue);
	IMPORT_C void WriteL(const TDesC8& aDes);
	IMPORT_C void WriteL(const TDesC16& aDes);
	IMPORT_C void WriteL(const TDesC8& aDes,TInt aLength);
	IMPORT_C TInt PushL();
	IMPORT_C void Pop();
	IMPORT_C void WriteL(const TAny* aPtr,TInt aLength);
	IMPORT_C void WriteReal64L(TReal64 aValue);
private:
	MStreamBuf* iBuf;
	};

/** Write stream onto a descriptor. */
class RDesWriteStream : public RWriteStream
	{
public:
	IMPORT_C RDesWriteStream();
	IMPORT_C RDesWriteStream(TDes8& aDes);
	IMPORT_C void OpenL(TDes8& aDes);
	IMPORT_C void Close();
	IMPORT_C void CommitL();
	};

/** Read stream onto a descriptor. */
class RDesReadStream : public RReadStream
	{
public:
	IMPORT_C RDesReadStream();
	IMPORT_C RDesReadStream(const TDesC8& aDes);
	IMPORT_C void OpenL(const TDesC8& aDes);
	IMPORT_C void Close();
	};

// TSwizzle belongs to the SDK e32base.h, which is not in this tree either
// (kernelhwsrv/kernel/eka/include/e32base.h is the kernel build's reduced
// copy and has no TSwizzle).  gdi.h uses it for CGraphicsContext::iPicture,
// so it is declared here, ahead of the <gdi.h> include that needs it.
template <class T>
class TSwizzle
	{
public:
	TSwizzle() : iPtr(0) {}
	TSwizzle(T* aPtr) : iPtr(aPtr) {}
	T* AsPtr() const { return iPtr; }
	TSwizzle& operator=(T* aPtr) { iPtr=aPtr; return *this; }
	T* operator->() const { return iPtr; }
	T& operator*() const { return *iPtr; }
	TBool IsPtr() const { return iPtr!=0; }
private:
	T* iPtr;
	};

// Serialisation of a swizzled pointer: a null marker plus the object's own
// ExternalizeL.  Reconstructing a swizzled object needs a factory for T that
// GDI does not provide (the concrete picture type lives elsewhere), so a
// non-null marker leaves instead of inventing an object.
template <class T>
inline void ExternalizeL(const TSwizzle<T>& aSwizzle,RWriteStream& aStream)
	{
	const T* p=aSwizzle.AsPtr();
	aStream.WriteUint8L(p?1:0);
	if (p)
		p->ExternalizeL(aStream);
	}

template <class T>
inline void InternalizeL(TSwizzle<T>& aSwizzle,RReadStream& aStream)
	{
	if (aStream.ReadUint8L())
		User::Leave(KErrNotSupported);
	aSwizzle=0;
	}

// TUid, as in the SDK s32strm.h.
inline RWriteStream& operator<<(RWriteStream& aStream,const TUid& aUid)
	{ aStream.WriteUint32L(static_cast<TUint32>(aUid.iUid)); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TUid& aUid)
	{ aUid.iUid=static_cast<TInt32>(aStream.ReadUint32L()); return aStream; }

// TReal (64-bit IEEE double), as the SDK s32strm.h spells it out.
inline RWriteStream& operator<<(RWriteStream& aStream,TReal64 aValue)
	{ aStream.WriteReal64L(aValue); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TReal64& aValue)
	{ aValue=aStream.ReadReal64L(); return aStream; }

// TStreamId, likewise (stores identify their streams by it).
inline RWriteStream& operator<<(RWriteStream& aStream,const TStreamId& aId)
	{ aStream.WriteUint32L(aId.Value()); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TStreamId& aId)
	{ aId=TStreamId(aStream.ReadUint32L()); return aStream; }

// Generic pair: any T with member ExternalizeL/InternalizeL streams itself.
// SFINAE-constrained so plain data (TPoint, TSize, TInt8 ...) is *not* caught:
// the SDK declares those explicitly and the call sites that need them are in
// SDK headers this tree does not have.
template <class T>
inline auto operator<<(RWriteStream& aStream,const T& aRef)
	-> decltype(aRef.ExternalizeL(aStream), aStream)
	{ aRef.ExternalizeL(aStream); return aStream; }
template <class T>
inline auto operator>>(RReadStream& aStream,T& aRef)
	-> decltype(aRef.InternalizeL(aStream), aStream)
	{ aRef.InternalizeL(aStream); return aStream; }

// The POD cases the SDK spells out and these sources use.
inline RWriteStream& operator<<(RWriteStream& aStream,TInt8 aValue)
	{ aStream.WriteInt8L(aValue); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TInt8& aValue)
	{ aValue=aStream.ReadInt8L(); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream,TUint8 aValue)
	{ aStream.WriteUint8L(aValue); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TUint8& aValue)
	{ aValue=aStream.ReadUint8L(); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream,TInt16 aValue)
	{ aStream.WriteInt16L(aValue); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TInt16& aValue)
	{ aValue=aStream.ReadInt16L(); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream,TUint16 aValue)
	{ aStream.WriteUint16L(aValue); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TUint16& aValue)
	{ aValue=aStream.ReadUint16L(); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream,TInt32 aValue)
	{ aStream.WriteInt32L(aValue); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TInt32& aValue)
	{ aValue=aStream.ReadInt32L(); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream,TUint32 aValue)
	{ aStream.WriteUint32L(aValue); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TUint32& aValue)
	{ aValue=aStream.ReadUint32L(); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream,const TPoint& aPoint)
	{ aStream.WriteInt32L(aPoint.iX); aStream.WriteInt32L(aPoint.iY);
	  return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TPoint& aPoint)
	{ aPoint.iX=aStream.ReadInt32L(); aPoint.iY=aStream.ReadInt32L();
	  return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream,const TSize& aSize)
	{ aStream.WriteInt32L(aSize.iWidth); aStream.WriteInt32L(aSize.iHeight);
	  return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TSize& aSize)
	{ aSize.iWidth=aStream.ReadInt32L(); aSize.iHeight=aStream.ReadInt32L();
	  return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream,const TRect& aRect)
	{ aStream << aRect.iTl << aRect.iBr; return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TRect& aRect)
	{ aStream >> aRect.iTl >> aRect.iBr; return aStream; }

template <class T>
inline RWriteStream& operator<<(RWriteStream& aStream,const TSwizzle<T>& aSwizzle)
	{ ExternalizeL(aSwizzle,aStream); return aStream; }

template <class T>
inline RReadStream& operator>>(RReadStream& aStream,TSwizzle<T>& aSwizzle)
	{ InternalizeL(aSwizzle,aStream); return aStream; }

// TCheckedUid (declared in the genuine e32std.h): its 16-byte descriptor form.
inline RWriteStream& operator<<(RWriteStream& aStream,const TCheckedUid& aUid)
	{ aStream.WriteL(aUid.Des()); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TCheckedUid& aUid)
	{
	TBuf8<16> buf;
	aStream.ReadL(buf,16);
	aUid.Set(buf);
	return aStream;
	}

// Descriptor streaming: the SDK s32strm.h spells these out per width.  The
// wire format here is a 32-bit element count followed by the elements.
inline RWriteStream& operator<<(RWriteStream& aStream,const TDesC8& aDes)
	{ aStream.WriteL(aDes); return aStream; }
inline RWriteStream& operator<<(RWriteStream& aStream,const TDesC16& aDes)
	{ aStream.WriteL(aDes); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TDes8& aDes)
	{ aStream.ReadL(aDes); return aStream; }
inline RReadStream& operator>>(RReadStream& aStream,TDes16& aDes)
	{ aStream.ReadL(aDes); return aStream; }

template <TInt S>
inline RWriteStream& operator<<(RWriteStream& aStream,const TBufC<S>& aDes)
	{ aStream.WriteL(aDes); return aStream; }
template <TInt S>
inline RWriteStream& operator<<(RWriteStream& aStream,const TBuf<S>& aDes)
	{ aStream.WriteL(aDes); return aStream; }
template <TInt S>
inline RReadStream& operator>>(RReadStream& aStream,TBuf<S>& aDes)
	{ aStream.ReadL(aDes); return aStream; }

#endif
