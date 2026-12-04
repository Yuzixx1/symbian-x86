/* UsbWatcherInternalPSKeys.h -- substitute for the USB watcher publish &
   subscribe keys header.  The genuine component (usbwatcher) is not present
   in this workspace; only the keys the genuine sources use
   (AknsSrvSettings.cpp:623) are declared.  Values from the reference
   UsbWatcherInternalPSKeys.h. */
#ifndef USBWATCHERINTERNALPSKEYS_H__
#define USBWATCHERINTERNALPSKEYS_H__

// KPSUidUsbWatcher: the USB watcher P&S property category.
const TUid KPSUidUsbWatcher = { 0x101F7C02 };

// KUsbWatcherSelectedPersonality: the currently selected USB personality.
const TUint32 KUsbWatcherSelectedPersonality = 0x00000001;

#endif // USBWATCHERINTERNALPSKEYS_H__
