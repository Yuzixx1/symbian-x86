// hs_stubs.cpp -- moc-surrogate bodies for the image-local signals of the
// genuine hsmenuserviceprovider classes.  Q_OBJECT expands to nothing in
// this build (no moc), so a declared signal is an ordinary member with no
// body; the genuine sources that emit it need one to link.  Emitting
// records nothing: there is no Qt event delivery to wire to.
#include <qglobal.h>
#include <hsmenuentryremovedhandler.h>

void HsMenuEntryRemovedHandler::notify() {}
