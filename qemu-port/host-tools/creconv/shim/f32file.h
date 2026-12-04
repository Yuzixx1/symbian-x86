// Host shim for Symbian f32file.h — RFs/RFile over host stdio.
// File mode flag values follow kernelhwsrv/userlibandfileserver/fileserver/inc/f32file.h.
#ifndef __F32FILE_H_SHIM__
#define __F32FILE_H_SHIM__

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#include "e32std.h"

// TFileMode bits (genuine f32file.h)
const TUint EFileShareExclusive     = 0x00;
const TUint EFileShareReadersOnly   = 0x01;
const TUint EFileShareReadersOrWriters = 0x02;
const TUint EFileShareAny           = 0x03;
const TUint EFileStream              = 0x000;
const TUint EFileStreamText          = 0x100;
const TUint EFileRead                = 0x000;
const TUint EFileWrite               = 0x200;
const TUint EFileReadAsyncAll        = 0x400;
const TUint EFileWriteBuffered       = 0x800;
const TUint EFileWriteDirectIO       = 0x1000;
const TUint EFileReadBuffered        = 0x2000;
const TUint EFileReadDirectIO        = 0x4000;
const TUint EFileReadAheadOn         = 0x8000;
const TUint EFileReadAheadOff        = 0x10000;

// TSeek constants (genuine)
enum TSeek { ESeekNone = 0, ESeekAddress = 1, ESeekStart = 2, ESeekCurrent, ESeekEnd, ESeekLine, ESeekCharacter };

// UTF-16 -> UTF-8 conversion for host file names
inline std::string ShimWToA(const TDesC16& aDes)
	{
	std::string s;
	s.reserve((size_t)aDes.Length());
	for (TInt i = 0; i < aDes.Length(); i++)
		{
		TUint32 c = aDes.Ptr()[i];
		if (c < 0x80)
			s += (char)c;
		else if (c < 0x800)
			{
			s += (char)(0xC0 | (c >> 6));
			s += (char)(0x80 | (c & 0x3F));
			}
		else
			{
			s += (char)(0xE0 | (c >> 12));
			s += (char)(0x80 | ((c >> 6) & 0x3F));
			s += (char)(0x80 | (c & 0x3F));
			}
		}
	return s;
	}

class RFs
	{
public:
	TInt Connect() { return KErrNone; }
	void Close() {}
	TInt Delete(const TDesC16& aName)
		{
		if (::remove(ShimWToA(aName).c_str()) == 0)
			return KErrNone;
		return KErrNotFound;
		}
	TInt Replace(const TDesC16& anOldName, const TDesC16& aNewName)
		{
		std::string oldn = ShimWToA(anOldName);
		std::string newn = ShimWToA(aNewName);
		::remove(newn.c_str());
		if (::rename(oldn.c_str(), newn.c_str()) == 0)
			return KErrNone;
		return KErrGeneral;
		}
	TInt MkDir(const TDesC16&) { return KErrNone; }
	TInt SessionPath(const TDesC16&) { return KErrNone; }
	};

class RFile
	{
public:
	RFile() : iFile(0), iName(0) {}
	~RFile()
		{
		if (iFile)
			fclose((FILE*)iFile);
		free(iName);
		}
	TInt Open(RFs& /*aFs*/, const TDesC16& aName, TUint /*aMode*/)
		{
		SetName(aName);
		iFile = (void*)fopen(ShimWToA(aName).c_str(), "rb");
		return iFile ? KErrNone : KErrNotFound;
		}
	TInt Create(RFs& /*aFs*/, const TDesC16& aName, TUint aMode)
		{
		SetName(aName);
		iFile = (void*)fopen(ShimWToA(aName).c_str(), (aMode & EFileWrite) ? "wb" : "rb");
		return iFile ? KErrNone : KErrNoMemory;
		}
	TInt Replace(RFs& /*aFs*/, const TDesC16& aName, TUint /*aMode*/)
		{
		SetName(aName);
		iFile = (void*)fopen(ShimWToA(aName).c_str(), "wb");
		return iFile ? KErrNone : KErrNoMemory;
		}
	TInt Read(TDes8& aDes)
		{
		if (!iFile)
			return KErrBadHandle;
		size_t n = fread((void*)aDes.Ptr(), 1, (size_t)aDes.MaxLength(), (FILE*)iFile);
		aDes.SetLength((TInt)n);
		return KErrNone;
		}
	TInt Read(TDes8& aDes, TInt aLength)
		{
		if (!iFile)
			return KErrBadHandle;
		if (aLength > aDes.MaxLength())
			aLength = aDes.MaxLength();
		size_t n = fread((void*)aDes.Ptr(), 1, (size_t)aLength, (FILE*)iFile);
		aDes.SetLength((TInt)n);
		return KErrNone;
		}
	TInt Write(const TDesC8& aDes)
		{
		if (!iFile)
			return KErrBadHandle;
		if (fwrite(aDes.Ptr(), 1, (size_t)aDes.Length(), (FILE*)iFile) != (size_t)aDes.Length())
			return KErrGeneral;
		return KErrNone;
		}
	TInt Size(TInt& aSize)
		{
		if (!iFile)
			return KErrBadHandle;
		long cur = ftell((FILE*)iFile);
		fseek((FILE*)iFile, 0, SEEK_END);
		long end = ftell((FILE*)iFile);
		fseek((FILE*)iFile, cur, SEEK_SET);
		aSize = (TInt)end;
		return KErrNone;
		}
	TInt Seek(TSeek aLocation, TInt& aOffset)
		{
		if (!iFile)
			return KErrBadHandle;
		int w = (aLocation == ESeekStart) ? SEEK_SET : (aLocation == ESeekCurrent) ? SEEK_CUR : SEEK_END;
		if (fseek((FILE*)iFile, (long)aOffset, w) != 0)
			return KErrGeneral;
		aOffset = (TInt)ftell((FILE*)iFile);
		return KErrNone;
		}
	void Close()
		{
		if (iFile)
			fclose((FILE*)iFile);
		iFile = 0;
		}
	const char* Name() const { return iName ? iName : ""; }
private:
	void SetName(const TDesC16& aName)
		{
		free(iName);
		std::string s = ShimWToA(aName);
		iName = strdup(s.c_str());
		}
	void* iFile;
	char* iName;
	};

#endif // __F32FILE_H_SHIM__
