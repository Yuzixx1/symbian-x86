/* QSqlDatabase -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_QSQLDATABASE_H__
#define __HS_STUB_QSQLDATABASE_H__
#include <stub_any.h>
#include <qstring.h>

class QSqlDatabase : virtual public StubAny {
public:
    QSqlDatabase() {}
    template<class T> QSqlDatabase(const T&) {}
    template<class T1, class T2> QSqlDatabase(const T1&, const T2&) {}
    template<class T1, class T2, class T3> QSqlDatabase(const T1&, const T2&, const T3&) {}
    virtual ~QSqlDatabase() {}
    static bool contains(const QString&) { return true; }
    static QSqlDatabase database(const QString&) { return QSqlDatabase(); }
    static QSqlDatabase addDatabase(const char*, const QString&) { return QSqlDatabase(); }
    static void removeDatabase(const QString&) {}
};

#endif // __HS_STUB_QSQLDATABASE_H__
