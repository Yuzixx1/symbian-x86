/* qdatetime.h -- PORT SUBSTITUTE for the Qt date/time types the genuine
 * casoftwareregistry sources name (QDate year/month/day construction for
 * HbExtendedLocale::format).  No calendar behaviour is fabricated. */
#ifndef __QT_SHIM_QDATETIME_H__
#define __QT_SHIM_QDATETIME_H__
#include <stub_any.h>

#include <qglobal.h>

class QDate : public StubAny
    {
public:
    QDate(int aYear = 0, int aMonth = 0, int aDay = 0)
        : iYear(aYear), iMonth(aMonth), iDay(aDay) {}
    int year() const { return iYear; }
    int month() const { return iMonth; }
    int day() const { return iDay; }
    bool isValid() const { return iYear > 0 && iMonth > 0 && iDay > 0; }
private:
    int iYear;
    int iMonth;
    int iDay;
    };

class QTime : public StubAny
    {
public:
    QTime(int aHour = 0, int aMinute = 0) : iHour(aHour), iMinute(aMinute) {}
    int hour() const { return iHour; }
    int minute() const { return iMinute; }
private:
    int iHour;
    int iMinute;
    };

class QDateTime : public StubAny
    {
public:
    QDateTime() {}
    QDate date() const { return QDate(); }
    QTime time() const { return QTime(); }
    };

#endif // __QT_SHIM_QDATETIME_H__
