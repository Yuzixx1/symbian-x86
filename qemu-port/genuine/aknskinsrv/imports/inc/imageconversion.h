/* imageconversion.h -- substitute for the Image Conversion Library client
   header.  The genuine ICL component is not present in this workspace; this
   substitute declares only the API surface aknssrvwallpaperscaling.cpp uses
   (CImageDecoder, TFrameInfo).  All bodies are port stubs (zero-returning),
   never skin-server logic. */
#ifndef IMAGECONVERSION_H__
#define IMAGECONVERSION_H__

#include <e32base.h>
#include <f32file.h>
#include <gdi.h>

// The JPEG image type UID (reference imageconversion.h).
const TUid KImageTypeJPGUid = { 0x10005B1D };

NONSHARABLE_CLASS(TFrameInfo)
    {
    public:
        enum TFrameInfoFlags
            {
            ECanDither = 0x00000001,
            ETransparencyPossible = 0x00000002,
            EAlphaChannel = 0x00000004
            };
    public:
        TUint32 iFlags;
        TSize iOverallSizeInPixels;
        TDisplayMode iFrameDisplayMode;
    };

NONSHARABLE_CLASS(CImageDecoder) : public CBase
    {
    public:
        enum TOptions
            {
            EOptionNone = 0x00000000,
            EOptionAlwaysThread = 0x00000004
            };
    public:
        IMPORT_C static CImageDecoder* FileNewL( RFs& aFs,
            const TDesC& aSourceFilename, TOptions aOptions );
        IMPORT_C static CImageDecoder* FileNewL( RFs& aFs,
            const TDesC& aSourceFilename, TOptions aOptions, TUid aImageType );
        IMPORT_C virtual ~CImageDecoder();
        IMPORT_C const TFrameInfo& FrameInfo( TInt aFrameNumber = 0 );
        IMPORT_C void Convert( TRequestStatus* aRequestStatus,
            CFbsBitmap& aDestination, TInt aFrameNumber = 0 );
        IMPORT_C void Convert( TRequestStatus* aRequestStatus,
            CFbsBitmap& aDestination, CFbsBitmap& aDestinationMask,
            TInt aFrameNumber = 0 );
    };

#endif // IMAGECONVERSION_H__
