/* DRMHelper.h -- substitute for the DRM Helper client header.  The genuine
   DRM stack (drmhelper) is not present in this workspace; this substitute
   declares only the API surface AknSkinSrv.mmp's sources use (AknsSrv.cpp,
   AknsSrvUtils.cpp).  All bodies are port stubs (zero-returning), never
   skin-server logic. */
#ifndef DRMHELPER_H__
#define DRMHELPER_H__

#include <e32base.h>
#include <f32file.h>
#include <caf/cafplatform.h>

// Error codes the genuine sources test against (AknsSrv.cpp:1289,
// AknsSrvUtils.cpp:348); values from the reference e32err.h DRM range.
#ifndef KErrCANoRights
#define KErrCANoRights (-17421)
#endif
#ifndef KErrCANoPermission
#define KErrCANoPermission (-17422)
#endif

class CDRMHelperRightsConstraints : public CBase
    {
    public:
        IMPORT_C TBool FullRights();
        IMPORT_C TInt GetCountersL( TUint32& aCounter, TUint32& aOriginalCounter );
    };

class CDRMHelper : public CBase
    {
    public:
        enum TAutomatedType
            {
            EAutomatedTypeTheme = 0x00000001,
            EAutomatedTypeWallpaper = 0x00000002
            };
        enum TAutomatedUsage
            {
            EStart = 0x00000001,
            EFinish = 0x00000002
            };
    public:
        IMPORT_C static CDRMHelper* NewL();
        IMPORT_C ~CDRMHelper();
        IMPORT_C void SetAutomatedType( TAutomatedType aType );
        IMPORT_C TInt SetAutomatedSilent( const TDesC& aFileName, TBool aEnable );
        IMPORT_C TInt CanSetAutomated( const TDesC& aFileName, TBool& aCanSet );
        IMPORT_C TInt CheckRightsAmountL( const TDesC8& aContentUri );
        IMPORT_C TInt RemoveAutomated( const TDesC8& aContentUri );
        IMPORT_C void GetRightsDetailsL( const TDesC& aFileName,
            ContentAccess::TIntent aIntent,
            TBool& aExpired, TBool& aSendAllowed,
            CDRMHelperRightsConstraints*& aPlayConstraints,
            CDRMHelperRightsConstraints*& aDisplayConstraints,
            CDRMHelperRightsConstraints*& aExecuteConstraints,
            CDRMHelperRightsConstraints*& aPrintConstraints );
        IMPORT_C TInt ConsumeFile2( const TDesC& aFileName,
            ContentAccess::TIntent aIntent, TAutomatedUsage aUsage );
        IMPORT_C TInt ConsumeFile2( RFile& aFile,
            ContentAccess::TIntent aIntent, TAutomatedUsage aUsage );
    };

#endif // DRMHELPER_H__
