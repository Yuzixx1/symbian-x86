// s32strm.h -- SUBSTITUTE header for the Symbian SDK header of the same name.
// PORT GLUE, not upstream source.
//
// The public E32 stream headers (s32strm.h, s32std.h, s32file.h, s32mem.h,
// estor.h) are NOT part of this source tree: kernelhwsrv/ ships the kernel and
// EUSER user-side headers only, and appfw/apparchitecture ships sources that
// merely *include* them -- APLIST.MMP and APSERV.MMP both link estor.lib, whose
// bodies and headers live in a component this tree does not contain.
//
// This file declares exactly the subset the unmodified genuine APLIST/APSERV
// sources use.  The implementations live in genuine/aplist/imports/
// estor_stub.cpp and in the build's generated link stubs
// (genuine/aplist/imports/<module>_stubs.S): there is no stream store here, so
// every transfer leaves with KErrNotSupported instead of returning garbage.
//
// Nothing in this header may shadow a header that really exists in the tree.
#ifndef __S32STRM_H_STUB__
#define __S32STRM_H_STUB__

#include <e32std.h>
#include <e32cmn.h>
#include <e32base.h>

class RReadStream;
class RWriteStream;

/** Identifier of a stream inside a store. */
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

/** Streamed cardinality: the SDK's compact length prefix.  APSSERV's non-native
    application-type table is written as `TCardinality(count)` followed by the
    entries, so the type has to be complete in this build. */
class TCardinality
	{
public:
	TCardinality() : iValue(0) {}
	TCardinality(TInt aValue) : iValue(aValue) {}
	void InternalizeL(RReadStream& aStream);
	void ExternalizeL(RWriteStream& aStream) const;
	operator TInt() const { return iValue; }
	TCardinality& operator=(TInt aValue) { iValue=aValue; return *this; }
private:
	TInt iValue;
	};

/** The null stream id: what CStreamDictionary::At() answers for a UID that
    was never assigned (APAMDR.CPP/APGDOOR.CPP compare against it). */
const TStreamId KNullStreamId(0);

/** Map of UID -> stream id inside a document's root stream.  Real home is
    s32file.h; the appfw doors only AssignL/At/Internalize/Externalize it. */
class CStreamDictionary : public CBase
	{
public:
	IMPORT_C static CStreamDictionary* NewL();
	IMPORT_C static CStreamDictionary* NewLC();
	IMPORT_C void AssignL(TUid aUid,TStreamId aStreamId);
	IMPORT_C void UnassignL(TUid aUid);
	IMPORT_C TStreamId At(TUid aUid) const;
	IMPORT_C TUid At(TStreamId aId) const;
	IMPORT_C void InternalizeL(RReadStream& aStream);
	IMPORT_C void ExternalizeL(RWriteStream& aStream) const;
private:
	TUint32 iEntries[8];
	};

#include <f32file.h>

// The stream seek origins: the SDK's e32std.h spells them EStreamBeginning/
// EStreamMark/EStreamEnd and this tree's headers do not carry them at all.
// Spell them as const TSeek values over f32file.h's modes.
const TSeek EStreamBeginning = ESeekStart;
const TSeek EStreamMark = ESeekCurrent;
const TSeek EStreamEnd = ESeekEnd;

/** A position inside a store's host buffer (APAMDR's CopyStoreL carries it
    from CStreamStore::Position() to RWriteStream::WriteL's length). */
class TStreamPos
	{
public:
	TStreamPos(TInt anOffset=0) : iOff(anOffset) {}
	TInt Offset() const { return iOff; }
private:
	TInt iOff;
	};

/** Stream buffer base (ESTOR).  Only its existence and PushL()/Release() are
    needed; APAMDR.CPP releases a host buffer around a Detach(). */
class MStreamBuf
	{
public:
	enum TRead { ERead=1 };
	enum TWrite { EWrite=2 };
	virtual ~MStreamBuf();
	IMPORT_C void PushL();
	IMPORT_C void Release();
	IMPORT_C TStreamPos SeekL(TRead aRead,TSeek aSeek,TInt anOffset=0);
	IMPORT_C TStreamPos SeekL(TWrite aWrite,TSeek aSeek,TInt anOffset=0);
	};

/** A stream buffer over a caller-hosted memory block: the genuine ESTOR
    s32mem.h TMemBuf shape, which RDesReadStream::iSource is.  The substitute
    s32mem.h on this include path carries no buffer classes, so the stand-in
    lives here.  Genuine ESTOR.DLL constructs the buffer through its own
    RDesReadStream::Open and dispatches DoReadL(TAny*,TInt) on it through the
    vtable its own default constructor installs, so the data offsets and the
    virtual order are the genuine TMemBuf's: MStreamBuf's vtable puts
    DoReadL(TAny*,TInt) at slot 2, and this class's first declared virtual
    lands there behind the inherited destructor pair. */
class TMemBuf : public MStreamBuf
	{
public:
	void Set(TUint8* aPtr,TUint8* anEnd,TInt aMode)
		{
		iBase=aPtr;
		if (aMode&ERead)  { iRPtr=aPtr;  iREnd=anEnd; }
		if (aMode&EWrite) { iWPtr=aPtr;  iWEnd=anEnd; }
		}
protected:
	// The whole transfer in one go: the command-line descriptor is hosted in
	// full by the areas Set() marks, so the reads never reach UnderflowL.
	virtual TInt DoReadL(TAny* aPtr,TInt aMaxLength)
		{
		TInt len=iREnd-iRPtr;
		if (len>aMaxLength)
			len=aMaxLength;
		if (len>0)
			{
			Mem::Copy(aPtr,iRPtr,len);
			iRPtr+=len;
			}
		return len;
		}
private:
	TUint8* iRPtr;
	TUint8* iREnd;
	TUint8* iWPtr;
	TUint8* iWEnd;
	TUint8* iBase;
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
	IMPORT_C TInt ReadL(TAny* aPtr,TInt aLength);
	IMPORT_C TInt PushL(const TDesC8& aDes);
	IMPORT_C void Pop();
private:
	MStreamBuf* iBuf;
	};

/** Write-side stream interface used by the genuine serialisation code. */
class RWriteStream
	{
public:
	IMPORT_C RWriteStream();
	IMPORT_C RWriteStream(MStreamBuf* aBuf);   // APAMDR.CPP stream(buf) form
	void Attach(MStreamBuf* aBuf) { iBuf=aBuf; }
	MStreamBuf* Buf() const { return iBuf; }
	IMPORT_C void WriteInt8L(TInt8 aValue);
	IMPORT_C void WriteUint8L(TUint8 aValue);
	IMPORT_C void WriteInt16L(TInt16 aValue);
	IMPORT_C void WriteUint16L(TUint16 aValue);
	IMPORT_C void WriteInt32L(TInt32 aValue);
	IMPORT_C void WriteUint32L(TUint32 aValue);
	IMPORT_C void WriteL(const TDesC8& aDes);
	IMPORT_C void WriteL(const TDesC8& aDes,TInt aLength);
	IMPORT_C void WriteL(const TDesC16& aDes);
	IMPORT_C void WriteL(const TAny* aPtr,TInt aLength);
	// Whole-stream copy (SDK estor): APSSERV's icon-file copier writes a source
	// read stream out to a target write stream this way.
	IMPORT_C TInt WriteL(RReadStream& aStream);
	IMPORT_C TInt WriteL(RReadStream& aStream,TInt aLength);
	IMPORT_C TInt PushL();
	IMPORT_C void Pop();
	IMPORT_C void CommitL();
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
	IMPORT_C void Open(const TDesC8& aDes);   // APACMDLN.CPP uses the non-L form
	IMPORT_C void OpenL(const TDesC8& aDes);
	IMPORT_C void Close();
private:
	TMemBuf iSource;
	};

// TSwizzle belongs to the SDK e32base.h, which is not in this tree either
// (kernelhwsrv/kernel/eka/include/e32base.h is the kernel build's reduced copy
// and has no TSwizzle).  The APPARC application-info state uses it for its
// optional data members, so it is declared here ahead of the first use.
template <class T>
class TSwizzle
	{
public:
	TSwizzle() : iPtr(0), iIdVal(0) {}
	TSwizzle(T* aPtr) : iPtr(aPtr), iIdVal(0) {}
	TSwizzle(TStreamId anId) : iPtr(0), iIdVal(anId.Value()) {}
	T* AsPtr() const { return iPtr; }
	TSwizzle& operator=(T* aPtr) { iPtr=aPtr; iIdVal=0; return *this; }
	T* operator->() const { return iPtr; }
	T& operator*() const { return *iPtr; }
	TBool IsPtr() const { return iPtr!=0; }
	// ID-form swizzle (APAMDR's picture header can carry a stream id instead
	// of a live picture object).
	TBool IsId() const { return iPtr==0 && iIdVal!=0; }
	TStreamId AsId() const { return TStreamId(iIdVal); }
private:
	T* iPtr;
	TUint32 iIdVal;
	};

// Serialisation of a swizzled pointer: a null marker plus the object's own
// ExternalizeL.  Reconstructing a swizzled object needs a factory for T that
// APPARC does not provide here, so a non-null marker leaves instead of
// inventing an object.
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
// headers this tree does not have.
template <class T>
inline auto operator<<(RWriteStream& aStream,const T& aRef)
	-> decltype(aRef.ExternalizeL(aStream), aStream)
	{ aRef.ExternalizeL(aStream); return aStream; }
template <class T>
inline auto operator>>(RReadStream& aStream,T& aRef)
	-> decltype(aRef.InternalizeL(aStream), aStream)
	{ aRef.InternalizeL(aStream); return aStream; }

// The POD cases the SDK spells out and these sources use.  The wire format is
// the SDK's: little-endian, 32-bit element count then the elements for
// descriptors, straight values otherwise.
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

// Descriptor streaming: the SDK s32strm.h spells these out per width.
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

// Descriptor-array streaming: CApaAppData serialises its service UID and
// implementation-UID arrays through these (aplapplist.cpp ServiceArrayBufferL
// and friends).
template <class T>
inline RWriteStream& operator<<(RWriteStream& aStream,const CArrayFix<T>& aArray)
	{
	const TInt count=aArray.Count();
	aStream.WriteInt32L(count);
	for (TInt i=0;i<count;i++)
		aStream << aArray[i];
	return aStream;
	}

template <class T>
inline RReadStream& operator>>(RReadStream& aStream,CArrayFix<T>& aArray)
	{
	const TInt count=aStream.ReadInt32L();
	for (TInt i=0;i<count;i++)
		{
		T element=T();
		aStream >> element;
		aArray.AppendL(element);
		}
	return aStream;
	}

#endif // __S32STRM_H_STUB__
