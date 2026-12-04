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
// compile.  The implementations live in genuine/gdi/imports/estor_stub.cpp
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
	TStreamId() : iId(0) {}
	TStreamId(TUint32 aId) : iId(aId) {}
	TBool operator==(const TStreamId& aId) const { return iId==aId.iId; }
	TBool operator!=(const TStreamId& aId) const { return iId!=aId.iId; }
	TUint32 Value() const { return iId; }
	void InternalizeL(RReadStream& aStream);
	void ExternalizeL(RWriteStream& aStream) const;
public:
	TUint32 iId;
	};

/** Position of the seek pointer inside a stream (ESTOR). */
class TStreamPos
	{
public:
	TStreamPos() : iPos(0) {}
	TStreamPos(TInt aPos) : iPos(aPos) {}
	TInt Value() const { return iPos; }
	TStreamPos operator+(TInt aOffset) const { return TStreamPos(iPos+aOffset); }
	TStreamPos operator-(TInt aOffset) const { return TStreamPos(iPos-aOffset); }
	TStreamPos& operator+=(TInt aOffset) { iPos+=aOffset; return *this; }
	TInt operator-(const TStreamPos& aPos) const { return iPos-aPos.iPos; }
	TBool operator==(const TStreamPos& aPos) const { return iPos==aPos.iPos; }
	TBool operator!=(const TStreamPos& aPos) const { return iPos!=aPos.iPos; }
	TBool operator<(const TStreamPos& aPos) const { return iPos<aPos.iPos; }
private:
	TInt iPos;
	};

/** Stream buffer base (ESTOR): the byte sink/source behind RRead/RWriteStream.
 *
 * The SDK's classification of readable/writable buffers (TRead) and its seek
 * modes are kept; the concrete buffers below are this port's own, implemented
 * in genuine/wserv/imports/stream_shims.cpp over descriptors and over the
 * genuine CBufBase (whose Reset/Write/InsertL/ExpandL/ResizeL are EUSER
 * exports, so the buffer object itself is the real one).
 */
class MStreamBuf
	{
public:
	enum TRead { ERead, EWrite };
	enum TSeek { EStart, ECurrent, EEnd };

	virtual ~MStreamBuf();

	virtual TStreamPos TellL(TRead aRead) const = 0;
	virtual void SeekL(TRead aRead, TStreamPos aPos) = 0;
	/** Reads up to aLength bytes and returns the count actually read. */
	virtual TInt DoRead(TAny* aPtr, TInt aLength) = 0;
	/** Writes aLength bytes, growing the underlying buffer as needed. */
	virtual void DoWrite(const TAny* aPtr, TInt aLength) = 0;
	};

/** Descriptor-backed read buffer. */
class TDesReadBuf : public MStreamBuf
	{
public:
	void Open(const TDesC8& aDes) { iDes=&aDes; iPos=0; }
	TStreamPos TellL(TRead) const { return TStreamPos(iPos); }
	void SeekL(TRead, TStreamPos aPos) { iPos=aPos.Value(); }
	TInt DoRead(TAny* aPtr, TInt aLength);
	void DoWrite(const TAny*, TInt) { iPos=iPos; }
private:
	const TDesC8* iDes;
	TInt iPos;
	};

/** Descriptor-backed write buffer. */
class TDesWriteBuf : public MStreamBuf
	{
public:
	void Open(TDes8& aDes) { iDes=&aDes; iPos=0; }
	TStreamPos TellL(TRead) const { return TStreamPos(iPos); }
	void SeekL(TRead, TStreamPos aPos) { iPos=aPos.Value(); }
	TInt DoRead(TAny*, TInt) { return 0; }
	void DoWrite(const TAny* aPtr, TInt aLength);
private:
	TDes8* iDes;
	TInt iPos;
	};

/** CBufBase-backed buffer (the genuine dynamic buffer as the store). */
class CBufStreamBuf : public MStreamBuf
	{
public:
	void Open(const CBufBase& aBuf, TInt aPos) { iBuf=&aBuf; iPos=aPos; }
	TStreamPos TellL(TRead) const { return TStreamPos(iPos); }
	void SeekL(TRead, TStreamPos aPos) { iPos=aPos.Value(); }
	TInt DoRead(TAny* aPtr, TInt aLength);
	void DoWrite(const TAny* aPtr, TInt aLength);
private:
	const CBufBase* iBuf;
	TInt iPos;
	};

/** Read-side stream interface used by the genuine serialisation code. */
class RReadStream
	{
public:
	RReadStream();
	RReadStream(MStreamBuf* aBuf);
	void Attach(MStreamBuf* aBuf) { iBuf=aBuf; }
	MStreamBuf* Source() const { return iBuf; }
	TInt8 ReadInt8L();
	TUint8 ReadUint8L();
	TInt16 ReadInt16L();
	TUint16 ReadUint16L();
	TInt32 ReadInt32L();
	TUint32 ReadUint32L();
	void ReadL(TDes8& aDes);
	void ReadL(TDes8& aDes,TInt aLength);
	void ReadL(TDes16& aDes);
	void ReadL(TDes16& aDes,TInt aLength);
	TInt PushL(const TDesC8& aDes);
	TInt PushL();
	void Pop();
	TInt ReadL(TAny* aPtr,TInt aLength);
private:
	MStreamBuf* iBuf;
	TStreamPos iPushed;
	TBool iHasPushed;
	};

/** Write-side stream interface used by the genuine serialisation code. */
class RWriteStream
	{
public:
	RWriteStream();
	void Attach(MStreamBuf* aBuf) { iBuf=aBuf; }
	MStreamBuf* Buf() const { return iBuf; }
	MStreamBuf* Sink() const { return iBuf; }
	void WriteInt8L(TInt8 aValue);
	void WriteUint8L(TUint8 aValue);
	void WriteInt16L(TInt16 aValue);
	void WriteUint16L(TUint16 aValue);
	void WriteInt32L(TInt32 aValue);
	void WriteUint32L(TUint32 aValue);
	void WriteL(const TDesC8& aDes);
	void WriteL(const TDesC16& aDes);
	void WriteL(const TDesC8& aDes,TInt aLength);
	TInt PushL();
	void Pop();
	void CommitL();
	void WriteL(const TAny* aPtr,TInt aLength);
private:
	MStreamBuf* iBuf;
	TStreamPos iPushed;
	TBool iHasPushed;
	};

/** Write stream onto a descriptor. */
class RDesWriteStream : public RWriteStream
	{
public:
	RDesWriteStream();
	RDesWriteStream(TDes8& aDes);
	void OpenL(TDes8& aDes);
	void Close();
	void CommitL();
private:
	TDesWriteBuf iStorage;
	};

/** Read stream onto a descriptor. */
class RDesReadStream : public RReadStream
	{
public:
	RDesReadStream();
	RDesReadStream(const TDesC8& aDes);
	void OpenL(const TDesC8& aDes);
	void Close();
private:
	TDesReadBuf iStorage;
	};

/** Write stream onto a dynamic buffer, from a given start position (ESTOR). */
class RBufWriteStream : public RWriteStream
	{
public:
	RBufWriteStream();
	RBufWriteStream(CBufBase& aBuffer,TInt aStartPos=0);
	void Open(CBufBase& aBuffer,TInt aStartPos=0);
	void Close();
	void CommitL();
private:
	CBufStreamBuf iStorage;
	};

/** Read stream from a dynamic buffer. */
class RBufReadStream : public RReadStream
	{
public:
	RBufReadStream();
	RBufReadStream(const CBufBase& aBuffer,TInt aStartPos=0);
	void Open(const CBufBase& aBuffer,TInt aStartPos=0);
	void Close();
private:
	CBufStreamBuf iStorage;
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
