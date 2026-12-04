// scr_stubs.cpp -- PORT GLUE, not Symbian source.
//
// Inert bodies for the Usif::RSoftwareComponentRegistry client API the
// unmodified caappscanner sources call.  Everything here fails closed: the
// scan path sees no software components until a real registry replaces
// these bodies.  See genuine/caappscanner/build_caappscanner.py.

#include <e32std.h>
#include <e32base.h>
#include <usif/scr/scr.h>
#include <driveinfo.h>
#include <apgcli.h>

namespace Usif
    {
    TInt RSoftwareComponentRegistry::Connect()
        {
        return KErrNone;
        }

    void RSoftwareComponentRegistry::Close() {}

    void RSoftwareComponentRegistry::GetComponentL(
            TComponentId /*aComponentId*/, CComponentEntry& /*aEntry*/) const
        {
        User::Leave( KErrNotFound );
        }

    CPropertyEntry* RSoftwareComponentRegistry::GetComponentPropertyL(
            TComponentId /*aComponentId*/,
            const TDesC& /*aPropertyName*/) const
        {
        User::Leave( KErrNotFound );
        return 0;
        }

    TComponentId RSoftwareComponentRegistry::GetComponentIdForAppL(
            TUid /*aAppUid*/) const
        {
        User::Leave( KErrNotFound );
        return 0;
        }

    CComponentEntry* CComponentEntry::NewLC()
        {
        CComponentEntry* self = new (ELeave) CComponentEntry();
        CleanupStack::PushL( self );
        return self;
        }

    CComponentEntry::CComponentEntry() : iRemovable( EFalse ) {}

    CComponentEntry::~CComponentEntry() {}

    TBool CComponentEntry::IsRemovable() const { return iRemovable; }

    const TDesC& CComponentEntry::SoftwareType() const
        {
        _LIT( KNoSoftwareType, "" );
        return KNoSoftwareType();
        }

    TDriveList CComponentEntry::InstalledDrives() const { return TDriveList(); }

    CPropertyEntry::CPropertyEntry() : iType( EIntProperty ) {}

    CPropertyEntry::CPropertyEntry( TPropertyType aType ) : iType( aType ) {}

    CPropertyEntry::~CPropertyEntry() {}

    CPropertyEntry::TPropertyType CPropertyEntry::PropertyType() const
        {
        return iType;
        }

    TInt CPropertyEntry::IntValue() const { return 0; }

    const TDesC& CPropertyEntry::StrValue() const
        {
        _LIT( KEmpty, "" );
        return KEmpty();
        }
    }  // namespace Usif

// Inert RApaLsSession bodies for the app-arc queries caappscanner makes.
// Everything fails closed: no apps are reported until a real launcher
// session replaces these bodies.
RApaLsSession::RApaLsSession() {}

TInt RApaLsSession::Connect() { return KErrNone; }

void RApaLsSession::Close() {}

void RApaLsSession::SetNotify( TBool /*aNotify*/, TRequestStatus& aStatus )
    {
    TRequestStatus* s = &aStatus;
    User::RequestComplete( s, KErrNone );
    }

void RApaLsSession::CancelNotify() {}

TInt RApaLsSession::GetAllApps( TInt /*aScreenNumber*/ ) { return KErrNone; }

TInt RApaLsSession::GetNextApp( TApaAppInfo& /*aInfo*/ )
    {
    return KErrNotFound;
    }

TInt RApaLsSession::GetAppCapability(
        TApaAppCapabilityBuf& /*aBuf*/, TUid /*aAppUid*/ )
    {
    return KErrNotFound;
    }

TInt RApaLsSession::GetAppInfo( TApaAppInfo& /*aInfo*/, TUid /*aAppUid*/ )
    {
    return KErrNotFound;
    }

TInt RApaLsSession::GetAppType( TUid& /*aAppType*/, TUid /*aAppUid*/ )
    {
    return KErrNotFound;
    }

TInt RApaLsSession::GetDefaultScreenNumber( TInt& aScreenNumber ) const
    {
    aScreenNumber = 0;
    return KErrNone;
    }

TInt RApaLsSession::GetDefaultScreenNumber(
        TInt& aScreenNumber, const TUid& /*aAppUid*/ ) const
    {
    aScreenNumber = 0;
    return KErrNone;
    }

TInt RApaLsSession::UpdatedAppsInfoL( RArray<TApaAppUpdateInfo>& /*aInfo*/ )
    {
    return KErrNone;
    }
