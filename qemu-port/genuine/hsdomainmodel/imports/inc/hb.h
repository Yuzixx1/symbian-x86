/* Hb -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_HB_H__
#define __HS_STUB_HB_H__
#include <stub_any.h>
#include <qstring.h>

class Hb : virtual public StubAny {
public:
    Hb() {}
    template<class T> Hb(const T&) {}
    template<class T1, class T2> Hb(const T1&, const T2&) {}
    template<class T1, class T2, class T3> Hb(const T1&, const T2&, const T3&) {}
    virtual ~Hb() {}
    enum HbActionType { BackNaviAction = 1, HomeNaviAction = 2, ViewSwitchCachedFullScreen = 3 };
};

#endif // __HS_STUB_HB_H__
