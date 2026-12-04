// hs_stubs.cpp -- fail-closed bodies for the image-local Qt "signals" the
// unmodified genuine hsapplication sources emit.  Real Symbian builds get
// these from moc output compiled next to the sources; this build has no moc
// and no Qt event machinery, so each signal body is an empty notification
// (nothing is delivered to the string-only connect() records).  No invented
// logic: the bodies do nothing, matching "no listener can ever be wired".
#include <e32std.h>

class HsHomeScreen
    {
public:
    void exit();
    };

class HsStateMachine
    {
public:
    void event_exit();
    void event_toIdle();
    void event_toAppLib();
    };

class HsHomeScreenClientServiceProvider
    {
public:
    void requestFinished();
    };

void HsHomeScreen::exit() {}
void HsStateMachine::event_exit() {}
void HsStateMachine::event_toIdle() {}
void HsStateMachine::event_toAppLib() {}
void HsHomeScreenClientServiceProvider::requestFinished() {}
