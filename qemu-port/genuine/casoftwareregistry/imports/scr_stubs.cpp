// scr_stubs.cpp -- fail-closed bodies for the Software Component Registry
// and SIF notification client surface the unmodified casoftwareregistry
// sources call.  The genuine SCR/SIF servers (ossrv usif) are not in this
// workspace, so nothing here talks to a server: Connect() reports
// KErrNotSupported and every accessor returns a safe empty default.  The
// notifier is inert (NewL never leaves) so the genuine destructor path in
// CCaProgresScanner stays safe.
#include <e32std.h>
#include <usif/scr/scr.h>
#include <usif/scr/screntries.h>
#include <usif/sif/sifcommon.h>
#include <usif/sif/sifnotification.h>

namespace Usif
    {
    // --- CComponentEntry -------------------------------------------------
    CComponentEntry::CComponentEntry() : iRemovable(EFalse) {}
    CComponentEntry::~CComponentEntry() {}
    CComponentEntry* CComponentEntry::NewLC()
        {
        CComponentEntry* self = new (ELeave) CComponentEntry();
        CleanupStack::PushL(self);
        return self;
        }
    TBool CComponentEntry::IsRemovable() const { return EFalse; }
    const TDesC& CComponentEntry::Name() const { return KNullDesC; }
    const TDesC& CComponentEntry::Version() const { return KNullDesC; }
    const TDesC& CComponentEntry::Vendor() const { return KNullDesC; }
    const TDesC& CComponentEntry::SoftwareType() const { return KNullDesC; }
    TUint CComponentEntry::ComponentSize() const { return 0; }
    TDriveList CComponentEntry::InstalledDrives() const
        { return TDriveList(); }

    // --- CPropertyEntry --------------------------------------------------
    CPropertyEntry::CPropertyEntry( TPropertyType aType ) : iType( aType ) {}
    CPropertyEntry::~CPropertyEntry() {}
    CPropertyEntry::TPropertyType CPropertyEntry::PropertyType() const
        { return iType; }
    TInt CPropertyEntry::IntValue() const { return 0; }
    const TDesC& CPropertyEntry::StrValue() const { return KNullDesC; }

    // --- CScrLogEntry ----------------------------------------------------
    const TDesC& CScrLogEntry::ComponentName() const { return KNullDesC; }
    const TDesC& CScrLogEntry::ComponentVersion() const { return KNullDesC; }
    TTime CScrLogEntry::OperationTime() const { return TTime(0); }
    TScrComponentOperationType CScrLogEntry::OperationType() const
        { return EScrCompInstall; }

    // --- RSoftwareComponentRegistry --------------------------------------
    TInt RSoftwareComponentRegistry::Connect()
        { return KErrNotSupported; }
    void RSoftwareComponentRegistry::Close() { iHandle = 0; }
    TBool RSoftwareComponentRegistry::GetComponentL(
            TComponentId /*aId*/, CComponentEntry& /*aEntry*/) const
        { return EFalse; }
    CPropertyEntry* RSoftwareComponentRegistry::GetComponentPropertyL(
            TComponentId /*aId*/, const TDesC& /*aName*/) const
        { return 0; }
    void RSoftwareComponentRegistry::GetAppUidsForComponentL(
            TComponentId /*aId*/, RArray<TUid>& /*aUids*/) const {}
    TComponentId RSoftwareComponentRegistry::GetComponentIdL(
            const TDesC& /*aGlobalComponentId*/,
            const TDesC& /*aSoftwareType*/) const
        { return KNullComponentId; }
    void RSoftwareComponentRegistry::RetrieveLogEntriesL(
            RPointerArray<CScrLogEntry>& /*aLogEntries*/) const {}

    // --- CSifOperation data holders ---------------------------------------
    TUint CSifOperationStartData::Key() const { return 0; }
    TUsifOperationPhase CSifOperationStartData::OperationPhase() const
        { return EFinished; }
    const TDesC& CSifOperationStartData::GlobalComponentId() const
        { return KNullDesC; }
    const TDesC& CSifOperationStartData::SoftwareType() const
        { return KNullDesC; }
    TUint CSifOperationEndData::Key() const { return 0; }
    TInt CSifOperationEndData::ErrorCode() const { return KErrNotSupported; }
    TUint CSifOperationProgressData::Key() const { return 0; }
    TUsifOperationPhase CSifOperationProgressData::Phase() const
        { return EFinished; }
    TInt CSifOperationProgressData::CurrentProgess() const { return 0; }
    TInt CSifOperationProgressData::Total() const { return 1; }

    // --- CSifOperationsNotifier ------------------------------------------
    CSifOperationsNotifier::CSifOperationsNotifier(
            MSifOperationsHandler& aHandler ) : iHandler( aHandler ) {}
    CSifOperationsNotifier::~CSifOperationsNotifier() {}
    CSifOperationsNotifier* CSifOperationsNotifier::NewL(
            MSifOperationsHandler& aHandler)
        {
        // Inert, never leaves: the genuine ConstructL assigns the result to
        // a raw pointer member its destructor deletes, so a leave here would
        // run that destructor against the unassigned member.
        return new (ELeave) CSifOperationsNotifier( aHandler );
        }
    void CSifOperationsNotifier::SubscribeL( TUint /*aKey*/, TBool /*aNotif*/ ) {}
    void CSifOperationsNotifier::CancelSubscribeL( TUint /*aKey*/ ) {}
    }
