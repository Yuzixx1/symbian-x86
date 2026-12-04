/* DRMHelperServerInternalCRKeys.h -- substitute for the DRM Helper server
   CenRep key header.  The genuine DRM stack is not present in this workspace;
   only the constant the genuine sources read (AknsSrvSettings.cpp:548) is
   declared.  Value from the reference drmhelper internal CR keys. */
#ifndef DRMHELPERSERVERINTERNALCRKEYS_H__
#define DRMHELPERSERVERINTERNALCRKEYS_H__

// KCRUidDRMHelperServer: the DRM Helper server repository UID (reference
// drmhelperinternalcrkeys.h).
const TUid KCRUidDRMHelperServer = { 0x10201AEF };

// KDRMHelperServerNotification: the notification string key the skin server
// listens on (AknsSrvSettings.cpp).
const TUint32 KDRMHelperServerNotification = 0x00000001;

#endif // DRMHELPERSERVERINTERNALCRKEYS_H__
