/* hbextendedlocale.h -- PORT SUBSTITUTE for the Hb locale-formatting class,
 * genuinely absent from this workspace.  format() returns an empty QString:
 * the localized date format resource (r_qtn_date_usual_with_zero) lives in
 * the absent Hb locale runtime, so no formatted string can be produced
 * here.  The genuine resource STRING (upstream-symbian/oss.FCL.sf.mw.
 * classicui/uifw/AvKon/srcdata/avkon.rss:4745) is carried as documentation
 * only: "%D%M%Y%/0%1%/1%2%/2%3%/3". */
#ifndef __CASOFTWAREREGISTRY_SHIM_HBEXTENDEDLOCALE_H__
#define __CASOFTWAREREGISTRY_SHIM_HBEXTENDEDLOCALE_H__
#include <qglobal.h>
#include <qstring.h>
#include <qdatetime.h>

class HbExtendedLocale
    {
public:
    HbExtendedLocale() {}
    QString format(const QDate& aDate, const char* aFormat) const
        { Q_UNUSED(aDate); Q_UNUSED(aFormat); return QString(); }
    QString format(const QTime& aTime, const char* aFormat) const
        { Q_UNUSED(aTime); Q_UNUSED(aFormat); return QString(); }
    };

/* The genuine resource identifier the unmodified source passes to
 * HbExtendedLocale::format.  Empty: no Hb locale runtime exists to resolve
 * it, and format() above is fail-closed anyway. */
extern const char r_qtn_date_usual_with_zero[];

#endif // __CASOFTWAREREGISTRY_SHIM_HBEXTENDEDLOCALE_H__
