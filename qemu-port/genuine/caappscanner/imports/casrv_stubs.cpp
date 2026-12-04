// casrv_stubs.cpp -- PORT GLUE, not Symbian source.
//
// Inert bodies for the caserver-internal APIs the unmodified caappscanner
// sources call (camenu/cautils/scrclient/platformenv surfaces that are not
// in this tree: CCaInnerEntry, CCaInnerQuery, CCaStorageProxy,
// CCaSrvMmcHistory, CCaSrvEngUtils, DriveInfo, MenuUtils).  Everything here
// fails closed: the scan path sees no entries, no storage and no drives
// until the real services replace these bodies.
// See genuine/caappscanner/build_caappscanner.py.
#include <e32std.h>
#include <e32base.h>
#include <cainnerentry.h>
#include <cainnerquery.h>
#include <castorageproxy.h>
#include <casrvmmchistory.h>
#include <casrvengutils.h>
#include <driveinfo.h>
#include <cautils.h>

// ---------------------------------------------------------------------------
// CCaInnerEntry (cautils.lib surface used by the scanner)
// ---------------------------------------------------------------------------
CCaInnerEntry* CCaInnerEntry::NewL()
    {
    User::Leave( KErrNotSupported );
    return NULL;
    }

CCaInnerEntry* CCaInnerEntry::NewLC()
    {
    User::Leave( KErrNotSupported );
    return NULL;
    }

TInt CCaInnerEntry::GetId() const { return 0; }

TInt32 CCaInnerEntry::GetUid() const { return 0; }

const RBuf& CCaInnerEntry::GetText() const
    {
    static RBuf empty;
    return empty;
    }

TUint CCaInnerEntry::GetFlags() const { return 0; }

void CCaInnerEntry::SetUid( TInt32 /*aUid*/ ) {}

void CCaInnerEntry::SetRole( TUint /*aRole*/ ) {}

void CCaInnerEntry::SetFlags( TUint /*aFlags*/ ) {}

void CCaInnerEntry::SetTextL( const TDesC& /*aText*/, TBool /*aLocalized*/ ) {}

void CCaInnerEntry::SetIconDataL( const TDesC& /*aFilename*/,
        const TDesC& /*aSkinId*/, const TDesC& /*aApplicationId*/ ) {}

void CCaInnerEntry::AddAttributeL(
        const TDesC& /*aKey*/, const TDesC& /*aValue*/ ) {}

TBool CCaInnerEntry::FindAttribute(
        const TDesC& /*aKey*/, TDes& /*aAttrVal*/ )
    {
    return EFalse;
    }

void CCaInnerEntry::RemoveAttributeL( const TDesC& /*aKey*/ ) {}

void CCaInnerEntry::SetEntryTypeNameL( const TDesC& /*aTypeName*/ ) {}

// ---------------------------------------------------------------------------
// CCaInnerQuery
// ---------------------------------------------------------------------------
CCaInnerQuery* CCaInnerQuery::NewLC()
    {
    User::Leave( KErrNotSupported );
    return NULL;
    }

void CCaInnerQuery::SetUid( TUint /*aUid*/ ) {}

void CCaInnerQuery::SetRole( TInt /*aRole*/ ) {}

void CCaInnerQuery::SetFlagsOn( TUint /*aFlagsOn*/ ) {}

void CCaInnerQuery::SetFlagsOff( TUint /*aFlagsOff*/ ) {}

void CCaInnerQuery::SetParentId( TInt /*aId*/ ) {}

void CCaInnerQuery::AddAttributeL(
        const TDesC& /*aKey*/, const TDesC& /*aValue*/ ) {}

void CCaInnerQuery::SetEntryTypeNames( CDesC16ArrayFlat* /*aArray*/ ) {}

// ---------------------------------------------------------------------------
// CCaStorageProxy (the persistent store is not in this tree)
// ---------------------------------------------------------------------------
void CCaStorageProxy::GetEntriesL( const CCaInnerQuery* /*aQuery*/,
        RPointerArray<CCaInnerEntry>& /*aEntries*/ ) {}

void CCaStorageProxy::GetEntriesIdsL( const CCaInnerQuery* /*aQuery*/,
        RArray<TInt>& /*aIds*/ ) {}

void CCaStorageProxy::AddL( CCaInnerEntry* /*aEntry*/, TBool /*aUpdate*/,
        TItemAppearance /*aItemAppearanceChange*/ ) {}

void CCaStorageProxy::OrganizeL( const RArray<TInt>& /*aEntryIds*/,
        TCaOperationParams /*aParams*/ ) {}

// ---------------------------------------------------------------------------
// CCaSrvMmcHistory
// ---------------------------------------------------------------------------
CCaSrvMmcHistory* CCaSrvMmcHistory::NewL()
    {
    User::Leave( KErrNotSupported );
    return NULL;
    }

void CCaSrvMmcHistory::LoadL( RFs& /*aFs*/, const TDesC& /*aFname*/ )
    {
    User::Leave( KErrNotSupported );
    }

void CCaSrvMmcHistory::SaveL( RFs& /*aFs*/, const TDesC& /*aFname*/ )
    {
    User::Leave( KErrNotSupported );
    }

void CCaSrvMmcHistory::InsertL( TUint /*aMmc*/ )
    {
    User::Leave( KErrNotSupported );
    }

TInt CCaSrvMmcHistory::Find( TUint /*aMmc*/ ) { return KErrNotFound; }

// ---------------------------------------------------------------------------
// CCaSrvEngUtils
// ---------------------------------------------------------------------------
TInt CCaSrvEngUtils::GetAppInfo(
        const CCaInnerEntry& /*aEntry*/, TApaAppInfo& /*aAppInfo*/ ) const
    {
    return KErrNotSupported;
    }

// ---------------------------------------------------------------------------
// DriveInfo (platformenv.lib surface)
// ---------------------------------------------------------------------------
namespace DriveInfo
    {
    TInt GetDefaultDrive( TDefaultDrives /*aDefaultDrive*/, TInt& aDrive )
        {
        aDrive = EDriveC;
        return KErrNone;
        }

    TInt GetDriveStatus( RFs& /*aFs*/, TInt /*aDrive*/, TUint& aStatus )
        {
        aStatus = 0;
        return KErrNone;
        }
    }

// ---------------------------------------------------------------------------
// MenuUtils (cautils.lib surface; cautils.h declares it)
// ---------------------------------------------------------------------------
TInt MenuUtils::GetTUint( const TDesC& /*aStr*/, TUint& aInt )
    {
    aInt = 0;
    return KErrNone;
    }

// ---------------------------------------------------------------------------
// Sized operator delete: EUSER's def exports the unsized form only.
// ---------------------------------------------------------------------------
void operator delete( void* aPtr, unsigned int )
    {
    User::Free( aPtr );
    }
