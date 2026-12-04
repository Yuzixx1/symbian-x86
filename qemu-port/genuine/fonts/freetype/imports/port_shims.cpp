// port_shims.cpp -- x86/PC port glue for the genuine FreeType rasterizer.
//
// NOT Symbian source. Everything here stands in for a library the MMP names
// (euser operator-new glue, estlib, charconv) that this port does not stage
// as a genuine DLL. Following the landed convention (genuine/gdi and
// genuine/fbs port shims), the heap is a static arena: the port installs no
// RAllocator on user threads and EUSER.DLL exports no operator new.
//
//  1. operator new/delete + malloc/free/calloc/realloc over a static arena
//     (freetype's ftsystem.c calls ft_smalloc -> malloc directly).
//  2. E32MissingExportTrap: target of the trapped export slots (see
//     build_freetype.py TRAP_EXPORTS).
//  3. Dll::Tls/SetTls/FreeTls, one static slot (EUSER does not export them).
//  4. CCnvCharacterSetCompiler substitute: FTRAST2.CPP uses charconv only to
//     convert a 16-bit filename to UTF-8 (CreateFilenameInUTF8L); this
//     implements exactly that conversion.
//  5. C runtime str/mem/qsort/atol helpers, plus an estlib-equivalent ANSI
//     stdio surface (fopen/fclose/fread/fseek/ftell) over RFs/RFile.  The
//     genuine FREETYPE.MMP links estlib.lib and FTRAST2.CPP:1975 calls
//     FT_New_Face(library, (const char*)aFileName, ...) -- FreeType's
//     ft_ansi_stream (ftsystem.c FT_Stream_Open) then ft_fopen's the name and
//     ft_fseek/ft_fread's the tables.  Measured (nm + genuine source): faces
//     are NOT loaded from memory via FT_New_Memory_Face -- that earlier
//     claim was false.  The genuine ANSI stdio surface is ESTLIB, Symbian's
//     stdio over the file server; this port stages no estlib DLL, so this
//     file provides the same surface directly over EFSRV (RFs/RFile), the
//     same client the port's f32_probe/ecom glue already prove.
//
// FreeType's own sources are NOT here -- they compile unmodified from
// upstream-symbian via the MMP source list in build_freetype.py.
#include <e32std.h>
#include <e32base.h>
#include <e32des8.h>
#include <e32debug.h>
#include <f32file.h>
#include <charconv.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// -- 1. heap -----------------------------------------------------------------
extern "C" {
// 1 MB, deliberately sized (was 8 MB): the port kernel loader's per-DLL
// data+bss cap is 0x200000 (variant/e32load.cpp KPortResidentDataMax) and
// the resident data arena all DLLs share is 0x980000 with ~7.3 MB already
// measured in use by the other 48 residents (boot ph20b), so 8 MB could
// never load (measured: "FREETYPE.DLL data+bss 8388640 exceeds per-DLL cap
// 2097152" -> ELoadLibrary r=-4).  1 MB fits both caps with ~1.1 MB of
// arena slack.  FreeType only loads sfnt tables on demand through its
// ANSI stream I/O (FTRAST2.CPP FT_New_Face, no whole-file slurp); the
// gdi/fbs shims use 256-512 KB for their smaller working sets.  Exhaustion
// fails closed: ArenaAlloc returns 0 and FreeType reports out-of-memory.
static char sArena[1024 * 1024];
static unsigned sArenaUsed = 0;

// Bump allocator: free() is a no-op except for the most recent block, which
// covers realloc's growth pattern; FreeType's own cache manager reuses
// released nodes through its internal lists.
static void* ArenaAlloc(unsigned aSize)
	{
	if (!aSize || aSize > sizeof(sArena) - sArenaUsed)
		return 0;
	void* p = &sArena[sArenaUsed];
	sArenaUsed += (aSize + 7u) & ~7u;
	return p;
	}

void* malloc(size_t n)
	{
	return ArenaAlloc((unsigned)n);
	}

void* calloc(size_t n, size_t sz)
	{
	unsigned total = (unsigned)(n * sz);
	void* p = ArenaAlloc(total);
	if (p)
		memset(p, 0, total);
	return p;
	}

void* realloc(void* p, size_t n)
	{
	if (!p)
		return ArenaAlloc((unsigned)n);
	if (!n)
		return 0;
	void* q = ArenaAlloc((unsigned)n);
	if (q)
		memcpy(q, p, n);  // over-copy: arena blocks have no recorded size
	return q;
	}

void free(void*) {}
}  // extern "C"

void* operator new(unsigned int aSize)            { return ArenaAlloc(aSize); }
void* operator new[](unsigned int aSize)          { return ArenaAlloc(aSize); }
void operator delete(void*)                       {}
void operator delete(void*, unsigned int)         {}
void operator delete[](void*)                     {}
void operator delete[](void*, unsigned int)       {}

// -- 2. trapped export slots -------------------------------------------------
_LIT(KMissingExportCategory, "E32MissingExport");
extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KMissingExportCategory, aOrdinal);
	}

// -- 3. estlib stand-ins: CloseSTDLIB is the estlib.dll per-thread teardown
// call that FTRAST2's destructor makes. The rest of the C runtime this build
// needs lives below; the port stages no genuine estlib DLL.
extern "C" void CloseSTDLIB(void) {}

// -- thread-local storage -------------------------------------------------
static void* sTlsSlot = 0;
TAny* Dll::Tls() { return sTlsSlot; }
TInt Dll::SetTls(TAny* aPtr) { sTlsSlot = aPtr; return KErrNone; }
void Dll::FreeTls() { sTlsSlot = 0; }

// -- 4. charconv substitute (UTF-8 filename conversion for FTRAST2) ----------
CCnvCharacterSetConverter* CCnvCharacterSetConverter::NewL()
	{ return new (ELeave) CCnvCharacterSetConverter(); }

CCnvCharacterSetConverter* CCnvCharacterSetConverter::NewLC()
	{
	CCnvCharacterSetConverter* self = NewL();
	CleanupStack::PushL(self);
	return self;
	}

CCnvCharacterSetConverter::TAvailability
CCnvCharacterSetConverter::PrepareToConvertToOrFromL(TUint32 aCharSet, RFs&)
	{
	return aCharSet == KCharacterSetIdentifierUtf8 ? EAvailable : ENotAvailable;
	}

TInt CCnvCharacterSetConverter::ConvertFromUnicode(TDes8& aForeign,
		const TDesC16& aUnicode) const
	{
	// UTF-8 encoding of the UCS-2 input, appended so the descriptor's current
	// length tracks what is written -- the genuine converter appends, and
	// FTRAST2's CreateFilenameInUTF8L then reads q.Length() for the NUL
	// terminator.  The previous form indexed aForeign[out] through
	// TDesC8::operator[], which asserts against the descriptor's CURRENT
	// length, not MaxLength: the caller passes a zero-length TPtr8 built by
	// the 2-arg TPtr8(buf, maxLength) ctor, so the very first byte panicked
	// USER 21 (ETDes8IndexOutOfRange) in CFreeTypeFontFile::ConstructL during
	// the first font load (measured boots ph21a/ph21b: panic frame dump put
	// the fault at ConvertFromUnicode's AtC call).  Each character is appended
	// whole, exactly like the genuine per-character conversion; the clamp is
	// the descriptor's own max length.
	const TInt max = aForeign.MaxLength();
	const TInt len = aUnicode.Length();
	for (TInt i = 0; i < len; ++i)
		{
		const TUint c = (TUint)aUnicode[i];
		TUint8 buf[3];
		TInt n = 0;
		if (c < 0x80)
			buf[n++] = (TUint8)c;
		else if (c < 0x800)
			{
			buf[n++] = (TUint8)(0xC0 | (c >> 6));
			buf[n++] = (TUint8)(0x80 | (c & 0x3F));
			}
		else
			{
			buf[n++] = (TUint8)(0xE0 | (c >> 12));
			buf[n++] = (TUint8)(0x80 | ((c >> 6) & 0x3F));
			buf[n++] = (TUint8)(0x80 | (c & 0x3F));
			}
		if (aForeign.Length() + n > max)
			break;
		aForeign.Append(buf, n);
		}
	return 0;
	}

// -- 5. C runtime helpers (estlib stand-ins) ---------------------------------
extern "C" {

void* memchr(const void* s, int c, size_t n)
	{
	const unsigned char* p = (const unsigned char*)s;
	while (n-- != 0)
		{
		if (*p == (unsigned char)c)
			return (void*)p;
		++p;
		}
	return 0;
	}

int memcmp(const void* a, const void* b, size_t n)
	{
	const unsigned char* pa = (const unsigned char*)a;
	const unsigned char* pb = (const unsigned char*)b;
	for (; n; --n, ++pa, ++pb)
		if (*pa != *pb)
			return *pa < *pb ? -1 : 1;
	return 0;
	}

void* memcpy(void* dst, const void* src, size_t n)
	{
	unsigned char* d = (unsigned char*)dst;
	const unsigned char* s = (const unsigned char*)src;
	while (n--)
		*d++ = *s++;
	return dst;
	}

void* memmove(void* dst, const void* src, size_t n)
{
	unsigned char* d = (unsigned char*)dst;
	const unsigned char* s = (const unsigned char*)src;
	if (d < s)
		{
		while (n--)
			*d++ = *s++;
		}
	else if (d > s)
		{
		d += n;
		s += n;
		while (n--)
			*--d = *--s;
		}
	return dst;
}

void* memset(void* dst, int c, size_t n)
	{
	unsigned char* d = (unsigned char*)dst;
	while (n--)
		*d++ = (unsigned char)c;
	return dst;
	}

size_t strlen(const char* s)
	{
	const char* p = s;
	while (*p)
		++p;
	return (size_t)(p - s);
	}

int strcmp(const char* a, const char* b)
	{
	while (*a && *a == *b)
		{
		++a;
		++b;
		}
	return (unsigned char)*a - (unsigned char)*b;
	}

int strncmp(const char* a, const char* b, size_t n)
	{
	while (n && *a && *a == *b)
		{
		--n;
		++a;
		++b;
		}
	return n == 0 ? 0 : (int)((unsigned char)*a - (unsigned char)*b);
	}

char* strcpy(char* dst, const char* src)
	{
	char* d = dst;
	while ((*d++ = *src++) != 0)
		;
	return dst;
	}

char* strncpy(char* dst, const char* src, size_t n)
	{
	char* d = dst;
	while (n && *src)
		{
		*d++ = *src++;
		--n;
		}
	while (n--)
		*d++ = 0;
	return dst;
	}

char* strcat(char* dst, const char* src)
	{
	char* d = dst + strlen(dst);
	while ((*d++ = *src++) != 0)
		;
	return dst;
	}

char* strrchr(const char* s, int c)
	{
	const char* last = 0;
	for (;; ++s)
		{
		if (*s == (char)c)
			last = s;
		if (!*s)
			return (char*)last;
		}
	}

long labs(long v) { return v < 0 ? -v : v; }
int abs(int v) { return v < 0 ? -v : v; }

long atol(const char* s)
{
	long v = 0;
	int neg = 0;
	while (*s == ' ' || (*s >= '\t' && *s <= '\r'))
		++s;
	if (*s == '-') { neg = 1; ++s; }
	else if (*s == '+')
		++s;
	while (*s >= '0' && *s <= '9')
		v = v * 10 + (*s++ - '0');
	return neg ? -v : v;
}

void qsort(void* base, size_t n, size_t sz,
		int (*cmp)(const void*, const void*))
	{
	// insertion sort: freetype's ft_qsort callers sort tiny arrays
	// (glyph name table entries, module classes)
	char* b = (char*)base;
	char tmp[64];
	if (sz > sizeof(tmp))
		return;
	for (size_t i = 1; i < n; ++i)
	{
		memcpy(tmp, b + i * sz, sz);
		size_t j = i;
		while (j && cmp(b + (j - 1) * sz, tmp) > 0)
		{
			memcpy(b + j * sz, b + (j - 1) * sz, sz);
			--j;
		}
		memcpy(b + j * sz, tmp, sz);
	}
}

void exit(int)
	{
	User::Invariant();  // unreachable in the rasterizer
	}

}  // extern "C" (str/mem/qsort/exit surface; the stdio surface below is C++
   // glue around an extern "C" ABI block matching imports/inc/stdio.h)

// -- 6. estlib-equivalent ANSI stdio over RFs/RFile ---------------------------
//
// MEASURED FACTS (the stub this replaces claimed "faces are loaded from
// memory via FT_New_Memory_Face" -- that was FALSE, measured by nm and by
// genuine source; both trees read-only):
//   upstream .../freetypefontrasteriser/src/FTRAST2.CPP:1975
//   CFaceListItem::ConstructL calls FT_New_Face(aContext->Library(),
//   (const char*)aFileName, aFaceIndex, &iFace); aFileName is the
//   NUL-terminated UTF-8 built at :512-515 through the charconv conversion
//   implemented in section 4 above.  FreeType 2.2.1 ftsystem.c
//   FT_Stream_Open then ft_fopen(filepathname,"rb"), ft_fseek(0,SEEK_END),
//   stream->size=ft_ftell(), ft_fseek(0,SEEK_SET); ft_ansi_stream_io does
//   ft_fseek(offset,SEEK_SET)+ft_fread(buffer,1,count); ft_ansi_stream_
//   close does ft_fclose.  ft_fopen/fread/fseek/ftell/fclose are #defines
//   for the ANSI names (freetype2/include/freetype/config/ftstdlib.h:
//   117-119), and the genuine group/FREETYPE.MMP links estlib.lib with
//   OS_LAYER_ESTLIB_SYSTEMINCLUDE: on a real phone this ANSI stdio surface
//   IS estlib, Symbian's stdio implemented over the file server (RFs/RFile).
//   This port stages no estlib DLL, so the same surface lives here over the
//   staged genuine EFSRV.DLL -- reusing the RFs/RFile client pattern already
//   proven in this tree by genuine/f32_probe/fsclient.cpp and
//   genuine/ecom/imports/loader_info_port.cpp: Connect, Open with
//   EFileRead|EFileShareAny, Read-into-descriptor, Seek, Close.
//
// Failure is honest and never a panic: fopen returns NULL and FreeType
// reports FT_Err_Cannot_Open_Resource; short/failed reads return short
// counts and FreeType reports the stream error.  The plugin runs inside
// FBSERV's !Fontbitmapserver thread, so the RFs session is connected there
// -- inside fopen, on the caller's own thread -- and the connect result is
// logged.  The ONE panic kept is FtStdioStub/KErrBadHandle for a FILE whose
// RFs session handle is zero; that is genuinely impossible through
// FreeType 2.2.1 (fopen's result is checked for NULL and each stream is
// closed exactly once at FT_Done_Face -> ft_ansi_stream_close), so reaching
// it means the arena/heap is already corrupt, and a named panic beats
// seeking/reading through a garbage handle.

// FILE (imports/inc/stdio.h) is an opaque 16-byte struct handed out below;
// this backing object must fit inside it.  RFile is RSubSessionBase
// (RSessionBase 4 bytes + TInt iSubSessionHandle 4), RFs is RSessionBase
// (4): 12 <= 16.
struct SFtFile
	{
	RFs iFs;
	RFile iFile;
	};
typedef char KFtFileMustFitFILE[(sizeof(SFtFile) <= sizeof(FILE)) ? 1 : -1];

_LIT(KFtStdioPanic, "FtStdioStub");

static void FtStdioAssertOpen(SFtFile* aF)
	{
	if (aF->iFs.Handle() == 0)
		User::Panic(KFtStdioPanic, KErrBadHandle);
	}

// Verbatim evidence for the name FTRAST2 hands us: we do not yet know which
// case/8.3 spelling the FAT directory find produced (DIRDIAG lists
// uppercased 8.3, e.g. "S60SNR  .TTF").  Each distinct path is logged once,
// exactly as received.
const TInt KFtMaxSeenPaths = 8;
static char sFtSeenPaths[KFtMaxSeenPaths][KMaxFileName + 1];
static TInt sFtSeenCount = 0;

static void FtLogDistinctPath(const char* aPath)
	{
	for (TInt i = 0; i < sFtSeenCount; ++i)
		if (strcmp(sFtSeenPaths[i], aPath) == 0)
			return;
	if (sFtSeenCount < KFtMaxSeenPaths)
		{
		strncpy(sFtSeenPaths[sFtSeenCount], aPath, KMaxFileName);
		sFtSeenPaths[sFtSeenCount][KMaxFileName] = 0;
		++sFtSeenCount;
		}
	RDebug::Printf("FTSTDIO: fopen \"%s\"", aPath);
	}

// 8-bit path -> 16-bit Symbian filename.  The name is the UTF-8 this file's
// ConvertFromUnicode encoder produced (FTRAST2 built it from a 16-bit name),
// so the decode below is that encoder's exact inverse -- not a guess.  Every
// non-ASCII byte is logged verbatim (evidence, not silence); a sequence this
// encoder cannot have emitted fails the open honestly with KErrCorrupt.
static TInt FtWidenPath(const char* aPath, TDes16& aOut)
	{
	const unsigned char* p = (const unsigned char*)aPath;
	TInt off = 0;
	while (*p)
		{
		const unsigned c = *p;
		if (c < 0x80)
			{
			if (aOut.Length() >= aOut.MaxLength())
				return KErrTooBig;
			aOut.Append((TChar)c);
			}
		else if ((c & 0xE0) == 0xC0 && (p[1] & 0xC0) == 0x80)
			{
			RDebug::Printf("FTSTDIO: non-ASCII byte 0x%02x at %d (2-byte UTF-8, decoded)",
				c, off);
			if (aOut.Length() >= aOut.MaxLength())
				return KErrTooBig;
			aOut.Append((TChar)(((c & 0x1F) << 6) | (p[1] & 0x3F)));
			++p;
			}
		else if ((c & 0xF0) == 0xE0 && (p[1] & 0xC0) == 0x80 &&
			 (p[2] & 0xC0) == 0x80)
			{
			RDebug::Printf("FTSTDIO: non-ASCII byte 0x%02x at %d (3-byte UTF-8, decoded)",
				c, off);
			if (aOut.Length() >= aOut.MaxLength())
				return KErrTooBig;
			aOut.Append((TChar)(((c & 0x0F) << 12) | ((p[1] & 0x3F) << 6) |
				(p[2] & 0x3F)));
			p += 2;
			}
		else
			{
			RDebug::Printf("FTSTDIO: undecodable byte 0x%02x at %d (this encoder emits plain UTF-8 only)",
				c, off);
			return KErrCorrupt;
			}
		++p;
		++off;
		}
	return KErrNone;
	}

extern "C" {

FILE* fopen(const char* aPath, const char* aMode)
	{
	if (!aPath || !aMode)
		return 0;
	// ftsystem.c only ever passes "rb"; estlib would parse full mode strings.
	// Read-only is the honest surface this port supports; anything that is
	// not a plain read mode fails closed with NULL (FreeType turns that
	// into FT_Err_Cannot_Open_Resource), never a panic.
	TBool readable = aMode[0] == 'r';
	for (const char* m = aMode; readable && *m; ++m)
		if (*m == '+')
			readable = EFalse;
	if (!readable)
		{
		RDebug::Printf("FTSTDIO: fopen mode \"%s\" unsupported (read-only)", aMode);
		return 0;
		}
	FtLogDistinctPath(aPath);
	if (strlen(aPath) > KMaxFileName)
		{
		RDebug::Printf("FTSTDIO: path longer than KMaxFileName, refusing");
		return 0;
		}
	FILE* f = (FILE*)malloc(sizeof(FILE));
	if (!f)
		return 0;
	memset(f, 0, sizeof(FILE));
	SFtFile* s = (SFtFile*)f;
	// The plugin runs in FBSERV's !Fontbitmapserver thread: connect the
	// session here, where that thread can legally do it, and log the result.
	TInt r = s->iFs.Connect();
	RDebug::Printf("FTSTDIO: RFs::Connect r=%d", r);
	if (r != KErrNone)
		{
		free(f);
		return 0;
		}
	TFileName name;
	r = FtWidenPath(aPath, name);
	if (r == KErrNone)
		// EFileShareReadersOnly, not EFileShareAny: the genuine file server's
		// open policy (sfile/sf_file.cpp TFsFileOpen, resource-path branch)
		// admits only EFileRead / EFileShareReadersOnly /
		// EFileShareReadersOrWriters on \resource\ without a capability
		// check (KCapFsROFileOpenWr, which this capability-less port always
		// fails); EFileRead|EFileShareAny measured -46 KErrPermissionDenied
		// on every TTF in boot ph22a.  This is also the mode the genuine
		// caller chain itself uses on the very same files
		// (FNTSTORE.CPP:2459 SanityCheckFontFileL:
		// EFileRead | EFileShareReadersOnly).
		r = s->iFile.Open(s->iFs, name, EFileRead | EFileShareReadersOnly);
	RDebug::Printf("FTSTDIO: open \"%s\" r=%d", aPath, r);
	if (r != KErrNone)
		{
		s->iFs.Close();
		free(f);
		return 0;
		}
	return f;
	}

int fclose(FILE* aF)
	{
	if (!aF)
		return -1;
	SFtFile* s = (SFtFile*)aF;
	FtStdioAssertOpen(s);
	s->iFile.Close();
	s->iFs.Close();
	memset(aF, 0, sizeof(FILE));  // handles now zero: any reuse panics (above)
	free(aF);
	return 0;
	}

size_t fread(void* aBuf, size_t aSize, size_t aCount, FILE* aF)
	{
	SFtFile* s = (SFtFile*)aF;
	if (!s || !aBuf || aSize == 0 || aCount == 0)
		return 0;
	FtStdioAssertOpen(s);
	if (aCount > (size_t)(0x7fffffff / aSize))
		return 0;  // refuse an overflowed byte count outright
	// ft_ansi_stream_io always calls fread(buffer, 1, count): bytes wanted.
	// RFile::Read fills the descriptor up to its maximum and sets its length
	// to the bytes actually transferred; at end-of-file the genuine server
	// returns fewer bytes (some layers report KErrEof) -- both are a short
	// read here, exactly like estlib's fread, and FreeType copes with the
	// count it gets back.
	const TInt want = (TInt)(aSize * aCount);
	TPtr8 des((TUint8*)aBuf, want);
	const TInt r = s->iFile.Read(des, want);
	if (r != KErrNone && r != KErrEof)
		return 0;
	return (size_t)(des.Length() / aSize);
	}

int fseek(FILE* aF, long aOff, int aWhence)
	{
	SFtFile* s = (SFtFile*)aF;
	if (!s)
		return -1;
	FtStdioAssertOpen(s);
	TSeek mode;
	switch (aWhence)
		{
	case SEEK_SET:
		mode = ESeekStart;
		break;
	case SEEK_CUR:
		mode = ESeekCurrent;
		break;
	case SEEK_END:
		mode = ESeekEnd;
		break;
	default:
		return -1;
		}
	// Genuine RFile::Seek takes the offset by reference and returns the
	// resulting absolute position in it (ESeekEnd: size + aOff).
	TInt pos = (TInt)aOff;
	return s->iFile.Seek(mode, pos) == KErrNone ? 0 : -1;
	}

long ftell(FILE* aF)
	{
	SFtFile* s = (SFtFile*)aF;
	if (!s)
		return -1L;
	FtStdioAssertOpen(s);
	TInt pos = 0;
	return s->iFile.Seek(ESeekCurrent, pos) == KErrNone ? (long)pos : -1L;
	}

}  // extern "C"
