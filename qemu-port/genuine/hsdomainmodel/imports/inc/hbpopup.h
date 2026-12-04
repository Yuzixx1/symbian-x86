/* HbPopup -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_HBPOPUP_H__
#define __HS_STUB_HBPOPUP_H__
#include <stub_any.h>
#include <qstring.h>

class HbPopup : virtual public StubAny {
public:
    HbPopup() {}
    template<class T> HbPopup(const T&) {}
    template<class T1, class T2> HbPopup(const T1&, const T2&) {}
    template<class T1, class T2, class T3> HbPopup(const T1&, const T2&, const T3&) {}
    virtual ~HbPopup() {}
    enum Timeout { NoTimeout = 0, DefaultTimeout = 1 };
    enum DismissPolicy { NoDismiss = 0, DismissOnTap = 1 };
};

#endif // __HS_STUB_HBPOPUP_H__
