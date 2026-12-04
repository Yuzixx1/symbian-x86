// s32file.h -- PORT GLUE, not upstream source.  Substitute for the SDK store
// header of the same name, for the GENUINE BAFL.DLL build only
// (genuine/fonts/fntstr/).  The file-store classes (CStreamStore/CFileStore/
// CDirectFileStore/RStoreReadStream) live in the s32std.h substitute, with
// the genuine signatures the fontstore sources call; this file carries the
// RFile-backed stream classes, implemented in ../estor_stub.cpp over the
// substitute stream layer (which leaves KErrNotSupported on every transfer --
// see estor_stub.cpp for the honest-state rationale).  The RFileBuf position
// accessors use plain TInt because the substitute s32strm.h layer has no
// TStreamPos/TRead; nothing in the fontstore sources calls them anyway.
#ifndef __S32FILE_H_BAFL_STUB__
#define __S32FILE_H_BAFL_STUB__

#include <s32strm.h>
#include <s32std.h>
#include <s32stor.h>
#include <f32file.h>

/** Byte sink/source over an open RFile, positioned explicitly. */
class RFileBuf : public MStreamBuf
	{
public:
	IMPORT_C RFileBuf();
	IMPORT_C void Attach(RFile& aFile);
	IMPORT_C TInt TellL() const;
	IMPORT_C void SeekL(TInt aPos);
	IMPORT_C TInt DoRead(TAny* aPtr,TInt aLength);
	IMPORT_C void DoWrite(const TAny* aPtr,TInt aLength);
	IMPORT_C TInt Pos() const { return iPos; }
private:
	RFile* iFile;
	TInt iPos;
	};

/** Read stream rooted in a file (ESTOR's RFileReadStream). */
class RFileReadStream : public RReadStream
	{
public:
	IMPORT_C RFileReadStream();
	IMPORT_C RFileReadStream(RFs& aFs,const TDesC& aName,TUint aFileMode=EFileRead);
	IMPORT_C TInt Open(RFs& aFs,const TDesC& aName,TUint aFileMode=EFileRead);
	IMPORT_C void Close();
private:
	RFile iFile;
	RFileBuf iStorage;
	};

/** Write stream rooted in a file (ESTOR's RFileWriteStream). */
class RFileWriteStream : public RWriteStream
	{
public:
	IMPORT_C RFileWriteStream();
	IMPORT_C RFileWriteStream(RFs& aFs,const TDesC& aName,TUint aFileMode=EFileWrite);
	IMPORT_C TInt Create(RFs& aFs,const TDesC& aName,TUint aFileMode=EFileWrite);
	IMPORT_C TInt Replace(RFs& aFs,const TDesC& aName,TUint aFileMode=EFileWrite);
	IMPORT_C TInt Open(RFs& aFs,const TDesC& aName,TUint aFileMode=EFileWrite);
	IMPORT_C void Close();
	IMPORT_C void CommitL();
private:
	RFile iFile;
	RFileBuf iStorage;
	};

#endif
