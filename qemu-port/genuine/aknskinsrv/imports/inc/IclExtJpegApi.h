/* IclExtJpegApi.h -- substitute for the ICL extended JPEG decoder API header.
   The genuine component (IclExtJpegApi) is not present in this workspace;
   this substitute declares only the API surface aknssrvwallpaperscaling.cpp
   uses: CExtJpegDecoder::FileNewL and the EHwImplementation UID.  All bodies
   are port stubs (zero-returning), never skin-server logic. */
#ifndef ICLEXTJPEGAPI_H__
#define ICLEXTJPEGAPI_H__

#include <imageconversion.h>

// EHwImplementation: the HW-accelerated JPEG decoder implementation UID
// (reference IclExtJpegApi.h).
const TUid KUidExtJpegDecoderHwImplementation = { 0x101FCF63 };

NONSHARABLE_CLASS(CExtJpegDecoder)
    {
    public:
        enum TDecoderImplementation
            {
            ESwImplementation = 0x00000001,
            EHwImplementation = 0x00000002
            };
        IMPORT_C static CImageDecoder* FileNewL( TDecoderImplementation aImpl,
            RFs& aFs, const TDesC& aSourceFilename,
            CImageDecoder::TOptions aOptions );
    };

#endif // ICLEXTJPEGAPI_H__
