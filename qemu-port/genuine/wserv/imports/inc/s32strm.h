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
// compile.  The implementations live in genuine/wserv/imports/
// stream_shims.cpp (WSERV.E32/WS32.DLL statically link this in-memory
// implementation; bitgdi/gdi/fbscli instead import the genuine ESTOR.DLL
// built by genuine/estor).
//
// [PH27] MStreamBuf below is now the GENUINE s32buf.h class, not a
// port-invented shape: the genuine ESTOR.DLL code that bitgdi calls
// dispatches through that vtable on buffers this shim constructs, so the
// virtual set and order are ABI (see the class comment).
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
	TInt Offset() const { return iPos; }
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

/** Seek base (genuine s32buf.h TStreamLocation). */
enum TStreamLocation
	{
	EStreamBeginning,
	EStreamMark,
	EStreamEnd
	};

/** Stream-to-stream transfer limit (genuine s32buf.h shape; the port's
 * buffers never take the DoReadL/DoWriteL transfer slots, they leave
 * KErrNotSupported like the genuine defaults). */
class TStreamTransfer
	{
public:
	enum TUnlimited { EUnlimited };
	TStreamTransfer() : iValue(-1) {}
	TStreamTransfer(TInt aMaxLength) : iValue(aMaxLength) {}
	TStreamTransfer(TUnlimited) : iValue(-1) {}
	TBool operator==(TInt aLength) const { return iValue==aLength; }
	TBool operator>(TInt aLength) const { return iValue<0 || iValue>aLength; }
	TStreamTransfer operator-(TInt aLength) const
		{ return iValue<0 ? TStreamTransfer(EUnlimited) : TStreamTransfer(iValue-aLength); }
	TStreamTransfer& operator-=(TInt aLength)
		{ if (iValue>=0) iValue-=aLength; return *this; }
	TInt Left() const { return iValue<0 ? KMaxTInt : iValue; }
private:
	TInt iValue;
	};

class MStreamInput;
class MStreamOutput;

/** Stream buffer base (ESTOR): the byte sink/source behind RRead/RWriteStream.
 *
 * [PH27] This declaration is the GENUINE one (estor inc/store/s32buf.h), not
 * a port-invented shape.  It matters beyond compilation: genuine ESTOR.DLL
 * is a resident provider in this port (bitgdi/gdi import
 * RReadStream::ReadUint16L etc. from it), and the genuine code running there
 * dispatches reads and writes VIRTUALLY through the vtable the genuine header
 * declares -- slot 2 is DoReadL(TAny*,TInt), slot 5 DoWriteL(const TAny*,TInt),
 * slot 8 DoSeekL.  A port-constructed buffer handed to genuine code (exactly
 * what CPlaybackGc::InternalizeL does: RBufReadStream::Open over the redraw
 * store's CBufSeg, passed through CFbsBitGc::InternalizeL into ESTOR) is
 * called at those slots.  The previous port-invented interface (a virtual
 * destructor, then TellL/SeekL/DoRead/DoWrite) put TellL at slot 2, so
 * genuine DoReadL landed on TellL, which returned the position instead of
 * reading: every read "succeeded" with zero bytes consumed and garbage in
 * the target, silently (PHASE-27 boot 3 measured it as
 * "WSRVPLAY: Internalize origin=(2,16711680) clipRectSet=-1" -- the gc blob
 * re-read from its start).  Writes only worked by accident: genuine
 * DoWriteL(TAny*,TInt) happened to land on the port's DoWrite at slot 5.
 * The concrete buffers below now implement the genuine virtuals, so both
 * directions dispatch correctly.
 */
class MStreamBuf
	{
public:
	enum TRead { ERead = 0x01 };
	enum TWrite { EWrite = 0x02 };
	/** Type of mark in a stream (genuine s32buf.h: ERead/EWrite as flags). */
	typedef TInt TMark;
public:
	// Genuine public helpers (s32buf.h/s32buf.inl): non-virtual, dispatching
	// the virtuals above.
	TInt ReadL(TAny* aPtr, TInt aMaxLength)
		{ return DoReadL(aPtr, aMaxLength); }
	void WriteL(const TAny* aPtr, TInt aLength)
		{ DoWriteL(aPtr, aLength); }
	void SeekL(TMark aMark, TStreamPos aPos)
		{ DoSeekL(aMark, EStreamBeginning, aPos.Offset()); }
	TStreamPos TellL(TRead) const
		{ return ((MStreamBuf*)this)->DoSeekL(ERead, EStreamMark, 0); }
	TStreamPos TellL(TWrite) const
		{ return ((MStreamBuf*)this)->DoSeekL(EWrite, EStreamMark, 0); }
protected:
	MStreamBuf() {}
private:
	MStreamBuf(const MStreamBuf&);
	MStreamBuf& operator=(const MStreamBuf&);
	// The genuine virtual interface (s32buf.h declaration order -- the ABI
	// that ESTOR.DLL's ReadL/WriteL/TellL dispatch through; no virtual
	// destructor, exactly like the genuine class):
	virtual void DoRelease();                                                    // slot 0
	virtual void DoSynchL();                                                      // slot 1
	virtual TInt DoReadL(TAny* aPtr, TInt aMaxLength);                           // slot 2
	virtual TInt DoReadL(TDes8& aDes, TInt aMaxLength, TRequestStatus& aStatus); // slot 3
	virtual TStreamTransfer DoReadL(MStreamInput& anInput, TStreamTransfer aTransfer); // slot 4
	virtual void DoWriteL(const TAny* aPtr, TInt aLength);                       // slot 5
	virtual TInt DoWriteL(const TDesC8& aDes, TInt aMaxLength, TRequestStatus& aStatus); // slot 6
	virtual TStreamTransfer DoWriteL(MStreamOutput& anOutput, TStreamTransfer aTransfer); // slot 7
	virtual TStreamPos DoSeekL(TMark aMark, TStreamLocation aLocation, TInt anOffset); // slot 8
	};

/** Descriptor-backed read buffer. */
class TDesReadBuf : public MStreamBuf
	{
public:
	void Open(const TDesC8& aDes) { iDes=&aDes; iPos=0; }
private:
	TInt DoReadL(TAny* aPtr, TInt aMaxLength);
	TStreamPos DoSeekL(TMark aMark, TStreamLocation aLocation, TInt anOffset);
private:
	const TDesC8* iDes;
	TInt iPos;
	};

/** Descriptor-backed write buffer. */
class TDesWriteBuf : public MStreamBuf
	{
public:
	void Open(TDes8& aDes) { iDes=&aDes; iPos=0; }
private:
	void DoWriteL(const TAny* aPtr, TInt aLength);
	TStreamPos DoSeekL(TMark aMark, TStreamLocation aLocation, TInt anOffset);
private:
	TDes8* iDes;
	TInt iPos;
	};

/** CBufBase-backed buffer (the genuine dynamic buffer as the store). */
class CBufStreamBuf : public MStreamBuf
	{
public:
	void Open(const CBufBase& aBuf, TInt aPos) { iBuf=&aBuf; iPos=aPos; }
private:
	TInt DoReadL(TAny* aPtr, TInt aMaxLength);
	void DoWriteL(const TAny* aPtr, TInt aLength);
	TStreamPos DoSeekL(TMark aMark, TStreamLocation aLocation, TInt anOffset);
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
