/* QCoreApplication -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_QCOREAPPLICATION_H__
#define __HS_STUB_QCOREAPPLICATION_H__
#include <stub_any.h>
#include <qstring.h>
#include <qobject.h>

class QCoreApplication : virtual public QObject {
public:
    QCoreApplication() {}
    template<class T> QCoreApplication(const T&) {}
    template<class T1, class T2> QCoreApplication(const T1&, const T2&) {}
    template<class T1, class T2, class T3> QCoreApplication(const T1&, const T2&, const T3&) {}
    virtual ~QCoreApplication() {}
    static QCoreApplication* instance() { static QCoreApplication s; return &s; }
};

#endif // __HS_STUB_QCOREAPPLICATION_H__
