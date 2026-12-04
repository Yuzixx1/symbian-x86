// usif/scr/scr.h -- PORT SUBSTITUTE (owned by genuine/caappscanner).
// The genuine Software Component Registry client is not in this workspace;
// everything here fails closed via imports/scr_stubs.cpp.
#ifndef __CAAPPSCANNER_USIF_SCR_SCR_H__
#define __CAAPPSCANNER_USIF_SCR_SCR_H__

#include <e32base.h>
#include <f32file.h>

namespace Usif
    {
    typedef TUint TComponentId;
    const TComponentId KNullComponentId = 0;

    NONSHARABLE_CLASS( CComponentEntry )
        {
    public:
        static IMPORT_C CComponentEntry* NewLC();
        IMPORT_C CComponentEntry();
        IMPORT_C ~CComponentEntry();
        IMPORT_C TBool IsRemovable() const;
        IMPORT_C const TDesC& SoftwareType() const;
        IMPORT_C TDriveList InstalledDrives() const;
    private:
        TBool iRemovable;
        };

    NONSHARABLE_CLASS( CPropertyEntry )
        {
    public:
        enum TPropertyType
            {
            EIntProperty = 0,
            ELocalizedProperty
            };
    public:
        IMPORT_C CPropertyEntry();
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

    NONSHARABLE_CLASS( RSoftwareComponentRegistry )
        {
    public:
        IMPORT_C TInt Connect();
        IMPORT_C void Close();
        IMPORT_C void GetComponentL(TComponentId aId,
                CComponentEntry& aEntry) const;
        IMPORT_C CPropertyEntry* GetComponentPropertyL(TComponentId aId,
                const TDesC& aName) const;
        IMPORT_C TComponentId GetComponentIdForAppL(TUid aAppUid) const;
        };
    }

#endif // __CAAPPSCANNER_USIF_SCR_SCR_H__
