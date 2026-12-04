// barsread.h -- PORT GLUE (genuine/eikctl/imports/inc), not upstream source.
//
// Resource reader (BAFL) surface used by EIKCTL/EIKCOCTL.  Superset of the
// uikon chunk's substitute: the number editors read real-valued resource fields
// with TResourceReader::ReadReal64(), which the shared copy does not declare.
// Bodies are link stubs; nothing here shadows a genuine tree header.
#ifndef __AK_EIKCTL_BARSREAD_H_STUB__
#define __AK_EIKCTL_BARSREAD_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <badesca.h>

class TResourceReader
	{
public:
	IMPORT_C void SetBuffer(const TDesC8* aBuffer);
	IMPORT_C TInt8 ReadInt8();
	IMPORT_C TUint8 ReadUint8();
	IMPORT_C TInt16 ReadInt16();
	IMPORT_C TUint16 ReadUint16();
	IMPORT_C TInt32 ReadInt32();
	IMPORT_C TUint32 ReadUint32();
	IMPORT_C TReal ReadReal32();
	IMPORT_C TReal ReadReal64();
	// Build-independent text reads are INLINE in the genuine BARSREAD.H: in a
	// _UNICODE build (this port's define set) they call the genuine 16-bit
	// exports, which BAFLu.DEF does export (@155/@156/@157).  Declaring them
	// IMPORT_C here used to leave the symbols unresolved at link time, and
	// this chunk's stub pass turned them into zero-returning stubs
	// (imports/eikctl_stubs.S, imports/eikcoctl_stubs.S), so every ReadTPtrC()
	// / ReadHBufCL() call consumed ZERO bytes of the resource buffer and the
	// remaining fixed-size fields walked past the buffer end -- the BAFL 4
	// panic on R_AKN_NOTIFYUI_BUTTONS (the alert dialog's softkey CBA: two
	// unicode LTEXT fields skipped, then the 4th button's WORD read one byte
	// past the 35-byte resource).  The inline bodies below are the genuine
	// BARSREAD.H _UNICODE ones, verbatim semantics.  Ptr() also loses the
	// bogus const qualifier here: the genuine export is non-const
	// (_ZN15TResourceReader3PtrEv @160), and the const spelling fell to a
	// zero-returning stub too.
	IMPORT_C TPtrC16 ReadTPtrC16();
	IMPORT_C TPtrC16 ReadTPtrC16(TInt aIndex, const TDesC8* aBuffer);
	IMPORT_C HBufC16* ReadHBufC16L();
	inline TPtrC ReadTPtrC();
	inline TPtrC ReadTPtrC(TInt aIndex, HBufC8* aBuffer);
	inline HBufC* ReadHBufCL();
	// CEikHotKeyTable walks a raw resource block with Ptr/Advance/Rewind.
	IMPORT_C const TUint8* Ptr();
	IMPORT_C void Advance(TInt aLength);
	IMPORT_C void Rewind(TInt aLength);
	IMPORT_C TPtrC8 ReadTPtrC8();
	IMPORT_C void ReadL(TDes& aDes);
	IMPORT_C void ReadDesC8ArrayL(CDesC8Array& aArray);
	IMPORT_C void ReadDesC16ArrayL(CDesC16Array& aArray);
	IMPORT_C CDesC8ArrayFlat* ReadDesC8ArrayL();
	IMPORT_C CDesC16ArrayFlat* ReadDesC16ArrayL();

private:
	// ABI-verbatim to the genuine BARSREAD.H (apputils/inc): a 12-byte impl,
	// not a bare buffer pointer.  The old 4-byte `const TDesC8* iBuffer`
	// undersized every stack TResourceReader, so the genuine BAFL SetBuffer
	// (which writes iBuffer AND iCurrentPtr through the 12-byte impl)
	// overwrote 8 bytes of the caller's adjacent stack object -- the same
	// shim-ABI drift family as the uikon chunk's copy (PHASE-10, GDI 6
	// EGdiPanic_TypefaceNameOverflow in EIKSRVS).
	TUint8 iImpl[12];
	};

// Genuine BARSREAD.H _UNICODE inline bodies (see the note in the class).
inline TPtrC TResourceReader::ReadTPtrC()
	{
	return ReadTPtrC16();
	}

inline TPtrC TResourceReader::ReadTPtrC(TInt aIndex, HBufC8* aBuffer)
	{
	return ReadTPtrC16(aIndex, aBuffer);
	}

inline HBufC* TResourceReader::ReadHBufCL()
	{
	return ReadHBufC16L();
	}

class CResourceFile;

class RResourceReader
	{
public:
	IMPORT_C void OpenLC(const CResourceFile* aFile, TInt aResourceId);
	IMPORT_C void OpenL(const CResourceFile* aFile, TInt aResourceId);
	IMPORT_C void Close();
	IMPORT_C TUint8 ReadUint8L();
	IMPORT_C TUint16 ReadUint16L();
	IMPORT_C TInt8 ReadInt8L();
	IMPORT_C TInt16 ReadInt16L();
	IMPORT_C TInt32 ReadInt32L();
	IMPORT_C TUint32 ReadUint32L();
	IMPORT_C TReal ReadReal32L();
	IMPORT_C TReal ReadReal64L();
	IMPORT_C TPtrC16 ReadTPtrCL();
	IMPORT_C TPtrC8 ReadTPtrC8L();
	IMPORT_C void ReadL(TDes& aDes);

private:
	const CResourceFile* iFile;
	TInt iReserved[4];
	};

#endif // __AK_EIKCTL_BARSREAD_H_STUB__
