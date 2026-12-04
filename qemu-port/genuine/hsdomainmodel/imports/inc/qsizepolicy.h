/* QSizePolicy -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_QSIZEPOLICY_H__
#define __HS_STUB_QSIZEPOLICY_H__
#include <stub_any.h>
#include <qstring.h>

class QSizePolicy : virtual public StubAny {
public:
    QSizePolicy() {}
    template<class T> QSizePolicy(const T&) {}
    template<class T1, class T2> QSizePolicy(const T1&, const T2&) {}
    template<class T1, class T2, class T3> QSizePolicy(const T1&, const T2&, const T3&) {}
    virtual ~QSizePolicy() {}
    enum Policy { Ignored = 0, Fixed = 1, Minimum = 2, Maximum = 3, Preferred = 4 };
};

#endif // __HS_STUB_QSIZEPOLICY_H__
