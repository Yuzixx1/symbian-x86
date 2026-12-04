/* usbpersonalityids.h -- substitute for the USB watcher personality header.
   The genuine component (usbwatcher) is not present in this workspace; only
   the constant the genuine sources use (AknsSrvSettings.cpp) is declared.
   Values from the reference usbpersonalityids.h. */
#ifndef USBPERSONALITYIDS_H__
#define USBPERSONALITYIDS_H__

// KUsbPersonalityIdMS: the USB mass-storage personality id the skin server
// checks the active personality against.
const TInt KUsbPersonalityIdMS = 0x1000;

#endif // USBPERSONALITYIDS_H__
