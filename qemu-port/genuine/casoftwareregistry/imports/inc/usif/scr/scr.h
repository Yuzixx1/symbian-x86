/* usif/scr/scr.h -- PORT SUBSTITUTE (owned by genuine/casoftwareregistry).
 * The genuine Software Component Registry client (ossrv usif/scr) is not in
 * this workspace; this header declares exactly the surface the unmodified
 * casoftwareregistry sources call, and every body lives in
 * imports/scr_stubs.cpp and fails closed (no SCR server exists to talk to).
 * KSoftwareTypeJava carries the genuine SDK value ("java", the Usif
 * software-type literal the unmodified source compares against). */
#ifndef __CASOFTWAREREGISTRY_USIF_SCR_SCR_H__
#define __CASOFTWAREREGISTRY_USIF_SCR_SCR_H__

#include <e32base.h>
#include <f32file.h>

namespace Usif
    {
    typedef TUint TComponentId;
    const TComponentId KNullComponentId = 0;
    _LIT(KSoftwareTypeJava, "java");

    enum TScrComponentOperationType
        {
        EScrCompInstall = 0,
        EScrCompUnInstall,
        EScrCompUpgrade,
        EScrCompHidden
        };

    NONSHARABLE_CLASS( CComponentEntry ) : public CBase
        {
    public:
        static IMPORT_C CComponentEntry* NewLC();
        IMPORT_C CComponentEntry();
        IMPORT_C ~CComponentEntry();
        IMPORT_C TBool IsRemovable() const;
        IMPORT_C const TDesC& Name() const;
        IMPORT_C const TDesC& Version() const;
        IMPORT_C const TDesC& Vendor() const;
        IMPORT_C const TDesC& SoftwareType() const;
        IMPORT_C TUint ComponentSize() const;
        IMPORT_C TDriveList InstalledDrives() const;
    private:
        TBool iRemovable;
        };

    NONSHARABLE_CLASS( CPropertyEntry ) : public CBase
        {
    public:
        enum TPropertyType
            {
            EIntProperty = 0,
            ELocalizedProperty
            };
    public:
        IMPORT_C virtual ~CPropertyEntry();
        IMPORT_C TPropertyType PropertyType() const;
        IMPORT_C virtual TInt IntValue() const;
        IMPORT_C virtual const TDesC& StrValue() const;
    protected:
        IMPORT_C CPropertyEntry( TPropertyType aType );
        TPropertyType iType;
        };

    NONSHARABLE_CLASS( CIntPropertyEntry ) : public CPropertyEntry
        {
        };

    NONSHARABLE_CLASS( CLocalizablePropertyEntry ) : public CPropertyEntry
        {
        };

    NONSHARABLE_CLASS( CScrLogEntry ) : public CBase
        {
    public:
        IMPORT_C const TDesC& ComponentName() const;
        IMPORT_C const TDesC& ComponentVersion() const;
        IMPORT_C TTime OperationTime() const;
        IMPORT_C TScrComponentOperationType OperationType() const;
        };

    NONSHARABLE_CLASS( RSoftwareComponentRegistry )
        {
    public:
        RSoftwareComponentRegistry() : iHandle( 0 ) {}
        IMPORT_C TInt Connect();
        IMPORT_C void Close();
        IMPORT_C TBool GetComponentL(TComponentId aId,
                CComponentEntry& aEntry) const;
        IMPORT_C CPropertyEntry* GetComponentPropertyL(TComponentId aId,
                const TDesC& aName) const;
        IMPORT_C void GetAppUidsForComponentL(TComponentId aId,
                RArray<TUid>& aUids) const;
        IMPORT_C TComponentId GetComponentIdL(const TDesC& aGlobalComponentId,
                const TDesC& aSoftwareType) const;
        IMPORT_C void RetrieveLogEntriesL(
                RPointerArray<CScrLogEntry>& aLogEntries) const;
    private:
        TUint iHandle;
        };
    }

#endif // __CASOFTWAREREGISTRY_USIF_SCR_SCR_H__
