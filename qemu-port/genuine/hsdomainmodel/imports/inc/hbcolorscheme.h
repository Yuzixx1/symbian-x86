/* HbColorScheme -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_HBCOLORSCHEME_H__
#define __HS_STUB_HBCOLORSCHEME_H__
#include <stub_any.h>
#include <qstring.h>

class HbColorScheme : virtual public StubAny {
public:
    HbColorScheme() {}
    template<class T> HbColorScheme(const T&) {}
    template<class T1, class T2> HbColorScheme(const T1&, const T2&) {}
    template<class T1, class T2, class T3> HbColorScheme(const T1&, const T2&, const T3&) {}
    virtual ~HbColorScheme() {}
    static StubAny color(int) { static StubAny s; return s; }
};

#endif // __HS_STUB_HBCOLORSCHEME_H__
