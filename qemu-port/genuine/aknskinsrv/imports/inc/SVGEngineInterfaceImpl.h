/* SVGEngineInterfaceImpl.h -- substitute for the SVG engine interface header.
   The genuine SVG engine component is not present in this workspace; this
   substitute declares only the API surface aknssrvwallpaperscaling.cpp and
   its header use (CAknsSrvSVGImageDecoder derives MSvgRequestObserver and
   drives CSvgEngineInterfaceImpl).  All bodies are port stubs (zero-returning),
   never skin-server logic. */
#ifndef SVGENGINEINTERFACEIMPL_H__
#define SVGENGINEINTERFACEIMPL_H__

#include <e32base.h>
#include <f32file.h>
#include <w32std.h>
#include <bitstd.h>
#include <bitdev.h>

enum TSvgErrorCode
    {
    ESvgNoError = 0x00000000,
    ESvgFileNotFound = 0x00000001,
    ESvgDocumentNotValid = 0x00000002,
    ESvgDocumentNotAvailable = 0x00000003,
    ESvgNoMemory = 0x00000004,
    ESvgDiskFull = 0x00000005,
    ESvgUnknown = 0x00000006,
    ESvgMissingRequiredAttribute = 0x00000007,
    ESvgInvalidAttributeValue = 0x00000008
    };

enum TSvgPreserveAspectRatioType
    {
    ESvgPreserveAspectRatio_XmidYmid = 0x00000003
    };

enum TSvgMeetOrSliceType
    {
    ESvgMeetOrSlice_Meet = 0x00000001
    };

NONSHARABLE_CLASS(MSvgError)
    {
    public:
        virtual TBool HasError() = 0;
        virtual TBool IsWarning() = 0;
        virtual TSvgErrorCode ErrorCode() = 0;
        virtual ~MSvgError() {}
    };

class CSvgElementImpl;

NONSHARABLE_CLASS(MSvgRequestObserver)
    {
    public:
        virtual void UpdateScreen() = 0;
        virtual TBool ScriptCall( const TDesC& aScript,
            CSvgElementImpl* aCallerElement ) = 0;
        virtual TInt FetchImage( const TDesC& aUri, RFs& aSession,
            RFile& aFileHandle ) = 0;
        virtual void GetSmilFitValue( TDes& aSmilValue ) = 0;
        virtual void UpdatePresentation( const TInt32& aNoOfAnimation ) = 0;
        virtual TInt FetchFont( const TDesC& aUri, RFs& aSession,
            RFile& aFileHandle ) = 0;
        virtual ~MSvgRequestObserver() {}
    };

NONSHARABLE_CLASS(CSvgEngineInterfaceImpl) : public CBase
    {
    public:
        IMPORT_C static CSvgEngineInterfaceImpl* NewL( CFbsBitmap* aBitMap,
            MSvgRequestObserver* aRequestObserver, const TFontSpec& aFontSpec );
        IMPORT_C ~CSvgEngineInterfaceImpl();
        IMPORT_C void SetBackgroundColor( TUint32 aColor );
        IMPORT_C void SetDRMMode( TBool aDrmMode );
        IMPORT_C MSvgError* PrepareDom( const TDesC& aUri, TInt& aHandle );
        IMPORT_C MSvgError* UseDom( TInt& aHandle, CFbsBitmap* aBitMap,
            CFbsBitmap* aMaskBitMap );
        IMPORT_C MSvgError* UseDom( TInt& aHandle, CFbsBitmap* aBitMap );
        IMPORT_C void SetPreserveAspectRatio( TInt32 aAspectRatio,
            TSvgPreserveAspectRatioType aAlign, TSvgMeetOrSliceType aMeetOrSlice,
            TBool aIsAspectRatioSetFromAttribute );
        IMPORT_C void Start();
        IMPORT_C MSvgError* DeleteDom( TInt& aHandle );
    };

#endif // SVGENGINEINTERFACEIMPL_H__
