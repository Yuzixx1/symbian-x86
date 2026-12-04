/* disknotifyhandler.h -- substitute for the disk notification handler header.
   The genuine component (disknotifyhandler) is not present in this workspace;
   this substitute declares only the API surface AknsDriveMaster.cpp uses:
   MDiskNotifyHandlerCallback, TDiskEvent and CDiskNotifyHandler.  All bodies
   are port stubs (zero-returning), never skin-server logic. */
#ifndef DISKNOTIFYHANDLER_H__
#define DISKNOTIFYHANDLER_H__

#include <e32base.h>
#include <f32file.h>

// TDiskEvent: the fields the genuine HandleNotifyDisk reads (iType, iDrive,
// iInfo with TDriveInfo's iDriveAtt/iType).  Declared before the callback so
// the pure virtual can reference it; iType carries the callback's
// TDiskNotification values.
struct TDiskEvent
    {
    TInt iType;                    // MDiskNotifyHandlerCallback::TDiskNotification
    TInt iDrive;                   // TDriveNumber
    TDriveInfo iInfo;              // TDriveInfo (f32file.h)
    };

NONSHARABLE_CLASS(MDiskNotifyHandlerCallback)
    {
    public:
        enum TDiskNotification
            {
            EDiskAdded = 0x00000001,
            EDiskRemoved = 0x00000002,
            EDiskStatusChanged = 0x00000003
            };
        virtual void HandleNotifyDisk( TInt aError,
            const TDiskEvent& aEvent ) = 0;
        virtual ~MDiskNotifyHandlerCallback() {}
    };

NONSHARABLE_CLASS(CDiskNotifyHandler) : public CBase
    {
    public:
        IMPORT_C static CDiskNotifyHandler* NewL(
            MDiskNotifyHandlerCallback& aCallback, RFs& aFsSession );
        IMPORT_C virtual ~CDiskNotifyHandler();
        IMPORT_C TInt NotifyDisk();
    };

#endif // DISKNOTIFYHANDLER_H__
