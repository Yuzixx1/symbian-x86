// barsread.h -- PORT GLUE, not upstream source.
//
// Resource data reader (BAFL).  Superset of the graphics chunk's substitute,
// because CONE/UIKON read descriptor arrays out of resources as well as plain
// scalars.  Bodies are link stubs.
#ifndef __BARSREAD_H_STUB__
#define __BARSREAD_H_STUB__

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
	// Build-independent text reads are INLINE in the genuine BARSREAD.H: in a
	// _UNICODE build (this port's define set) they call the genuine 16-bit
	// exports, which BAFLu.DEF does export (@155/@156/@157/@159).  Declaring
	// them IMPORT_C here used to leave the symbols unresolved at link time,
	// and the uikon build's stub pass turned them into zero-returning stubs
	// (obj/eikcore_stubs.S, obj/eiksrv_stubs.S), so every ReadTPtrC() call
	// consumed ZERO bytes of the resource buffer and walked the remaining
	// fields past the buffer end -- the BAFL 4 panic on R_AKN_NOTIFYUI_
	// BUTTONS (the alert dialog's softkey CBA).  The inline bodies below are
	// the genuine BARSREAD.H _UNICODE ones, verbatim semantics.
	IMPORT_C TPtrC16 ReadTPtrC16();
	IMPORT_C TPtrC16 ReadTPtrC16(TInt aIndex, const TDesC8* aBuffer);
	IMPORT_C HBufC16* ReadHBufC16L();
	inline TPtrC ReadTPtrC();
	inline TPtrC ReadTPtrC(TInt aIndex, HBufC8* aBuffer);
	inline HBufC* ReadHBufCL();
	inline CDesCArrayFlat* ReadDesCArrayL();
	IMPORT_C TPtrC8 ReadTPtrC8();
	IMPORT_C void ReadL(TDes& aDes);
	IMPORT_C void ReadDesC8ArrayL(CDesC8Array& aArray);
	IMPORT_C void ReadDesC16ArrayL(CDesC16Array& aArray);
	IMPORT_C CDesC8ArrayFlat* ReadDesC8ArrayL();
	IMPORT_C CDesC16ArrayFlat* ReadDesC16ArrayL();

private:
	// ABI-verbatim to the genuine BARSREAD.H (apputils/inc): TResourceReader
	// is a 12-byte impl (KRsReaderSize), not a bare buffer pointer.  The old
	// 4-byte `const TDesC8* iBuffer` made every stack `TResourceReader` 8
	// bytes short, so the genuine BAFL SetBuffer (which writes iBuffer AND
	// iCurrentPtr through the 12-byte impl) overwrote 8 bytes of the caller's
	// adjacent stack object.  In CEikonEnv::NewDefaultCharFormatLayerL the
	// TBuf<KMaxTypefaceNameLength> `typeface` sat right after the reader:
	// SetBuffer stamped the resource buffer pointer (0x0776xxxx) into its
	// length word, and the next TCharFormat(typeface,height) ctor reached
	// TTypeface::SetName with that pointer as a "length" -- the GDI 6
	// EGdiPanic_TypefaceNameOverflow panic that killed !EikAppUiServer
	// (PHASE-10).  The genuine method set reads/writes only iImpl[0..11].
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

inline CDesCArrayFlat* TResourceReader::ReadDesCArrayL()
	{
	return ReadDesC16ArrayL();
	}

class CResourceFile;

/** Legacy resource reader (pre-6.0 API still used by CEikApplication). */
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
	IMPORT_C TPtrC16 ReadTPtrCL();
	IMPORT_C TPtrC8 ReadTPtrC8L();
	IMPORT_C void ReadL(TDes& aDes);

private:
	const CResourceFile* iFile;
	TInt iReserved[4];
	};

#endif // __BARSREAD_H_STUB__
