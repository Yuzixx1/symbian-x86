/* HbEvent -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_HBEVENT_H__
#define __HS_STUB_HBEVENT_H__
#include <stub_any.h>
#include <qstring.h>

class HbEvent : virtual public StubAny {
public:
    HbEvent() {}
    template<class T> HbEvent(const T&) {}
    template<class T1, class T2> HbEvent(const T1&, const T2&) {}
    template<class T1, class T2, class T3> HbEvent(const T1&, const T2&, const T3&) {}
    virtual ~HbEvent() {}
    enum EventType { SleepModeEnter = 1, SleepModeExit = 2 };
};

#endif // __HS_STUB_HBEVENT_H__
