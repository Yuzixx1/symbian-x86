// hs_stubs.cpp -- PORT GLUE, not Symbian source.
//
// Inert bodies for the client APIs the unmodified contentstorage sources call
// but whose provider components (SIF operations notifier, HB text resolver,
// the CaStorage sqlite engine, the CCaSrvManager plugin loader) are not built
// in this chunk.  Everything here fails closed: the server starts and serves
// an empty model until a real storage engine replaces these bodies.

#include <e32std.h>
#include <e32base.h>
#include <vwsdef.h>
#include <castoragefactory.h>
#include <casrvmanager.h>
#include <usif/scr/scr.h>
#include <usif/sif/sifnotification.h>
#include <hbtextresolversymbian.h>

// -- Usif::RSoftwareComponentRegistry (scr.h substitute) ----------------------
namespace Usif
    {
    TInt RSoftwareComponentRegistry::Connect()
        {
        return KErrNone;
        }

    void RSoftwareComponentRegistry::Close() {}

    // -- SIF operations notifier (sifnotification.h substitute) ---------------
    const TDesC16& CSifOperationStartData::SoftwareType() const
        {
        _LIT(KNoSoftwareType, "");
        return KNoSoftwareType();
        }

    TInt CSifOperationEndData::ErrorCode() const
        {
        return KErrNotSupported;
        }

    CSifOperationsNotifier* CSifOperationsNotifier::NewL(
            MSifOperationsHandler& /*aHandler*/)
        {
        User::Leave(KErrNotSupported);
        return 0;
        }

    CSifOperationsNotifier::~CSifOperationsNotifier() {}

    void CSifOperationsNotifier::SubscribeL(TUint /*aKey*/, TBool /*aImmediate*/) {}

    void CSifOperationsNotifier::CancelSubscribeL(TUint /*aKey*/) {}
    }

// -- HbTextResolverSymbian (hbtextresolversymbian.h substitute) ---------------
TBool HbTextResolverSymbian::Init(const TDesC& /*aFilename*/, const TDesC& /*aPath*/)
    {
    return EFalse;
    }

HBufC* HbTextResolverSymbian::LoadLC(const TDesC& /*aStringId*/)
    {
    HBufC* empty = KNullDesC().AllocL();
    CleanupStack::PushL(empty);
    return empty;
    }

// -- CaStorageFactory (castoragefactory.h substitute) -------------------------
class CCaStorage;

EXPORT_C CCaStorage* CaStorageFactory::NewDatabaseL()
    {
    // No sqlite storage engine is built in this chunk: the menu model stays
    // empty rather than silently fabricating entries.
    User::Leave(KErrNotSupported);
    return 0;
    }

// -- CCaSrvManager: the genuine casrvmanager.cpp is compiled in -- nothing.

// -- ECom (REComSession bodies beyond the destructor hook) --------------------
// The plug-in enumeration stays empty: no ECom server runs in this port, so
// CCaSrvManager::LoadPluginsL finds no scanner plugins and the menu model is
// empty until a real ECom client replaces this unit.
EXPORT_C TAny* REComSession::CreateImplementationL(TUid /*aImplementationUid*/,
        TInt32 /*aKeyOffset*/, TAny* /*aConstructionParameters*/)
    {
    User::Leave(KErrNotSupported);
    return 0;
    }

// -- SysUtil (sysutil.h substitute) ------------------------------------------
EXPORT_C TBool SysUtil::DiskSpaceBelowCriticalLevelL(RFs* /*aFs*/,
        TInt64 /*aBytes*/, TInt /*aDrive*/)
    {
    return EFalse;
    }

// -- DriveInfo (driveinfo.h substitute) --------------------------------------
EXPORT_C TInt DriveInfo::GetDefaultDrive(TDefaultDrive /*aDefaultDrive*/,
        TInt& aDrive)
    {
    aDrive = EDriveC;
    return KErrNone;
    }

// -- TVwsViewId default constructor (uikon vwsdef.h substitute) ---------------
EXPORT_C TVwsViewId::TVwsViewId()
    {
    iAppUid = TUid::Null();
    iViewUid = TUid::Null();
    }
