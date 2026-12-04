/* caf/cafplatform.h -- substitute for the Content Access Framework platform
   header.  The genuine CAF component (caf2) is not present in this workspace;
   this substitute declares only the API surface AknSkinSrv.mmp's sources use
   (AknsSrvUtils.cpp, AknsSrvFileBuffer.cpp): CContent/CData and the attribute
   / intent enumerations.  All bodies are port stubs (zero-returning), never
   skin-server logic. */
#ifndef CAF_CAFPLATFORM_H__
#define CAF_CAFPLATFORM_H__

#include <e32base.h>
#include <f32file.h>

namespace ContentAccess
    {

    enum TAttribute
        {
        EIsProtected = 0x00000001,
        ERightsNone = 0x00000002,
        ERightsHaveExpired = 0x00000003,
        ECanView = 0x00000004,
        EContentID = 0x00000005,
        EContentURI = 0x00000006
        };

    enum TIntent
        {
        EView = 0x00000001,
        EInstall = 0x00000002
        };

    enum TContentShareMode
        {
        EContentShareReadOnly = 0x00000001
        };

    class CData : public CBase
        {
        public:
            IMPORT_C virtual ~CData();
            IMPORT_C TInt Seek( TSeek aMode, TInt& aPos );
            IMPORT_C TInt Read( TDes8& aDes );
            IMPORT_C TInt Read( TDes8& aDes, TInt aLength );
        };

    class CContent : public CBase
        {
        public:
            IMPORT_C static CContent* NewL( const TDesC& aURI );
            IMPORT_C static CContent* NewLC( const TDesC& aURI );
            IMPORT_C static CContent* NewL( RFile& aFile );
            IMPORT_C static CContent* NewLC( RFile& aFile );
            IMPORT_C virtual ~CContent();
            IMPORT_C TInt GetAttribute( TInt aAttribute, TInt& aValue );
            IMPORT_C TInt GetStringAttribute( TInt aAttribute, TDes& aValue );
            IMPORT_C CData* OpenContentL( TIntent aIntent,
                TContentShareMode aShareMode );
        };

    } // namespace ContentAccess

// The genuine sources use EIsProtected / EInstall unqualified
// (AknsSrvUtils.cpp:271, :402); the reference CAF headers re-export the
// enumerations into the enclosing scope the same way.
using namespace ContentAccess;

#endif // CAF_CAFPLATFORM_H__
