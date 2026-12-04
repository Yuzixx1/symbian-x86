// apgicnfl.h -- PORT GLUE, not upstream source.
//
// APPARC icon/masked-bitmap helpers used by CEikApplication icons.
#ifndef __APGICNFL_H_STUB__
#define __APGICNFL_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <w32std.h>

/** Icon loader/observer (APPARC). */
class MApaAppIconObserver
	{
public:
	virtual void HandleIconEventL(TInt aEvent) = 0;
	};

/** System-colour aware icon store (APPARC). */
class CApaMaskedBitmap : public CBase
	{
public:
	IMPORT_C static CApaMaskedBitmap* NewL();
	IMPORT_C static CApaMaskedBitmap* NewLC();
	~CApaMaskedBitmap();

	IMPORT_C void SetSizeL(TInt aWidth, TInt aHeight);
	IMPORT_C void GetMask(TBool& aMask) const;
	IMPORT_C TBool IsMasked() const;
#include <fbs.h>

// The masked bitmap's two bitmaps (FBS).
	IMPORT_C CFbsBitmap* Mask() const;
	IMPORT_C CFbsBitmap* Bitmap() const;
	IMPORT_C TInt Handle() const;

public:
	TInt iReserved[8];
	};

#endif // __APGICNFL_H_STUB__
