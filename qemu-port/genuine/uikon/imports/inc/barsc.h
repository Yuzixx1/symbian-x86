// barsc.h -- PORT GLUE, not upstream source.
//
// Resource-file reader (BAFL).  The graphics chunk carries a smaller substitute
// for the same header (genuine/gdi/imports/inc/barsc.h); this one is the UIKON
// superset, since CONE reads signature and ownership as well as data.  Bodies
// are link stubs, so no resource file is actually opened.
#ifndef __BARSC_H_STUB__
#define __BARSC_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <f32file.h>

class RResourceFile
	{
public:
	IMPORT_C RResourceFile();
	IMPORT_C void OpenL(RFs& aFs, const TDesC& aName);
	IMPORT_C void OpenL(RFs& aFs, const TDesC& aName, TUint aFileOffset);
	IMPORT_C void Close();
	// Genuine BARSC.H declares Offset() inline as `return Offset2();`.
	// The port header used to declare it IMPORT_C, so CONE linked a
	// zero-return stub and every AddResourceFileL panicked with CONE 15.
	IMPORT_C TInt Offset2() const;
	inline TInt Offset() const { return Offset2(); }
	// Genuine BAFLu.DEF exports these as const members (_ZNK...).
	// Non-const declarations mangled differently and became zero-return
	// stubs, so resource reads yielded null descriptors.
	IMPORT_C HBufC8* AllocReadL(TInt aResourceId) const;
	IMPORT_C HBufC8* AllocReadLC(TInt aResourceId) const;
	IMPORT_C void ReadL(TInt aResourceId, TDes8& aDes) const;
	IMPORT_C void ReadL(TDes8& aDes, TInt aResourceId) const;
	IMPORT_C TInt OwnsResourceId(TInt aResourceId) const;
	IMPORT_C TInt OwnsResourceIdL(TInt aResourceId) const;
	IMPORT_C void ConfirmSignatureL(TInt aSignature);
	IMPORT_C void ConfirmSignatureL();
	IMPORT_C TInt SignatureL() const;
	IMPORT_C TUidType UidType() const;
	IMPORT_C void OpenL(RFs& aFs, const TDesC& aName, TUint aFileOffset,
	                    TInt aFileSize);

private:
	// Genuine BARSC.H: RResourceFile is KRscFileSize=24 bytes of opaque
	// impl storage.  The old 8-byte substitute let genuine BAFL OpenL write
	// past CONE's RResourceFile locals, corrupting the stack and producing
	// a GP fault on the first resource read.
	TUint8 iImpl[24];
	};

/** Legacy resource file (pre-6.0 API still used by CEikApplication). */
class CResourceFile : public CBase
	{
public:
	// Match genuine BaRsc2.h exactly: TUint offset, const methods, 24-byte
	// impl.  The old 40-byte object / wrong signatures made genuine BAFL
	// write past the cell and bind mismatched exports.
	IMPORT_C static CResourceFile* NewLC(RFs& aFs, const TDesC& aName,
	                                     TUint aFileOffset, TInt aFileSize);
	IMPORT_C static CResourceFile* NewL(RFs& aFs, const TDesC& aName,
	                                    TUint aFileOffset, TInt aFileSize);
	IMPORT_C virtual ~CResourceFile();

	IMPORT_C TInt Offset() const;
	IMPORT_C TInt OwnsResourceIdL(TInt aResourceId) const;
	IMPORT_C void ReadL(TDes8& aDes, TInt aResourceId) const;
	IMPORT_C HBufC8* AllocReadL(TInt aResourceId) const;
	IMPORT_C HBufC8* AllocReadLC(TInt aResourceId) const;
	IMPORT_C void ConfirmSignatureL(TInt aSignature);
	IMPORT_C void ConfirmSignatureL();
	IMPORT_C TInt SignatureL() const;
	IMPORT_C TUidType UidType() const;

private:
	TUint8 iImpl[24];
	};

#endif // __BARSC_H_STUB__
