/* bitmaptransforms.h -- substitute for the Bitmap Transforms API header.
   The genuine component (BitmapTransforms) is not present in this workspace;
   this substitute declares only the API surface aknssrvwallpaperscaling.cpp
   uses (CBitmapScaler).  All bodies are port stubs (zero-returning), never
   skin-server logic. */
#ifndef BITMAPTRANSFORMS_H__
#define BITMAPTRANSFORMS_H__

#include <e32base.h>
#include <gdi.h>

NONSHARABLE_CLASS(CBitmapScaler) : public CBase
    {
    public:
        IMPORT_C static CBitmapScaler* NewL();
        IMPORT_C virtual ~CBitmapScaler();
        IMPORT_C void Scale( TRequestStatus* aRequestStatus,
            CFbsBitmap& aSrcBitmap, const TSize& aDestinationSize,
            TBool aMaintainAspectRatio );
        IMPORT_C void Cancel();
    };

#endif // BITMAPTRANSFORMS_H__
