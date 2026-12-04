// hs_stubs.cpp -- moc-generated signal bodies for the image-local Q_OBJECT
// classes of the genuine casoftwareregistry build.  No moc exists in this
// workspace, so the signals the genuine sources emit have no compiled
// body from the sources themselves; these empty bodies supply the symbol
// (the same recipe as genuine/hsmenuservice/imports/hs_stubs.cpp for
// HsMenuEntryRemovedHandler::notify).  Delivery would need the moc signal
// machinery; without it the emitted notification is dropped (fail-closed,
// nothing is fabricated).
#include <e32std.h>
#include "cauninstallnotifier.h"     // genuine contentstorage_api/inc
#include "cauninstallobserver.h"     // genuine casoftwareregistry/s60/inc

void CaUninstallNotifier::progressChange(int /*componentId*/,
        int /*progressValue*/)
    {
    }

void CaUninstallObserver::signalprogressChange(int /*componentId*/,
        int /*valueOfProgress*/) const
    {
    }
