// s32buf.h -- SUBSTITUTE header (buffer streams).  PORT GLUE, not upstream.
//
// The buffer classes themselves (CBufBase/CBufFlat/CBufSeg) are declared by the
// genuine kernelhwsrv/kernel/eka/include/e32base.h, so they are NOT redeclared
// here.  What is missing from this tree is the *streams over them* -- ESTOR
// owns RBufReadStream/RBufWriteStream (see s32strm.h) -- and APLIST needs them
// to hand an application's service/implementation UID arrays to its clients
// (aplapplist.cpp: ServiceArrayBufferL, ServiceUidBufferL,
// ServiceOpaqueDataBufferL, ServiceImplArrayBufferL).
#ifndef __S32BUF_H_STUB__
#define __S32BUF_H_STUB__

#include <e32base.h>
#include <s32strm.h>

/** Stream access modes (SDK estor.h TMode). */
enum TMode
	{
	ERead=0x01,
	EWrite=0x02,
	EReadWrite=ERead|EWrite,
	EAppend=0x04,
	EReadAppend=ERead|EAppend,
	EWriteAppend=EWrite|EAppend,
	EReadWriteAppend=ERead|EWrite|EAppend
	};

/** Stream buffer over a CBufBase (ESTOR's TBufBuf).  APGPRIV.H derives HBufBuf
    from it, so its existence and that derivation are what APPARC's icon
    serialisation needs; the bodies are link stubs here. */
class TBufBuf : public MStreamBuf
	{
public:
	IMPORT_C TBufBuf();
	IMPORT_C TBufBuf(CBufBase& aBuf,TInt aPos,TInt aMode);
	IMPORT_C void Set(CBufBase& aBuf,TInt aPos,TInt aMode);   // APAMDR's HBufBuf::NewL
protected:
	IMPORT_C void DoRelease();
	CBufBase* iBuf;
	TInt iPos;
	TInt iMode;
	};

/** Write stream onto a CBufBase. */
class RBufWriteStream : public RWriteStream
	{
public:
	IMPORT_C RBufWriteStream();
	IMPORT_C RBufWriteStream(CBufBase& aBuf);
	IMPORT_C void Open(CBufBase& aBuf);
	IMPORT_C void OpenL(CBufBase& aBuf);
	IMPORT_C void OpenLC(CBufBase& aBuf);
	IMPORT_C void Truncate(CBufBase& aBuf);   // APACMDLN.CPP::StreamableAttributesLC
	IMPORT_C void Close();
	IMPORT_C void CommitL();
	IMPORT_C void Release();
	};

/** Read stream onto a CBufBase. */
class RBufReadStream : public RReadStream
	{
public:
	IMPORT_C RBufReadStream();
	IMPORT_C RBufReadStream(const CBufBase& aBuf);
	IMPORT_C void Open(const CBufBase& aBuf);   // APGCLI.CPP uses the non-L form
	IMPORT_C void OpenL(const CBufBase& aBuf);
	IMPORT_C void OpenLC(const CBufBase& aBuf);
	IMPORT_C void Close();
	};

/** 8-bit write stream onto a CBufBase. */
class RBuf8WriteStream : public RWriteStream
	{
public:
	IMPORT_C RBuf8WriteStream();
	IMPORT_C RBuf8WriteStream(CBufBase& aBuf);
	IMPORT_C void Open(CBufBase& aBuf);
	IMPORT_C void OpenL(CBufBase& aBuf);
	IMPORT_C void Close();
	IMPORT_C void CommitL();
	IMPORT_C void Release();
	};

/** 8-bit read stream onto a CBufBase. */
class RBuf8ReadStream : public RReadStream
	{
public:
	IMPORT_C RBuf8ReadStream();
	IMPORT_C RBuf8ReadStream(const CBufBase& aBuf);
	IMPORT_C void OpenL(const CBufBase& aBuf);
	IMPORT_C void Close();
	};

#endif // __S32BUF_H_STUB__
