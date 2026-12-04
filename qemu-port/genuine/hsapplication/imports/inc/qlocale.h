/* qlocale.h -- PORT SUBSTITUTE.  No locale database is wired; system()
 * returns an empty-locale whose name() is empty, so translation loads
 * degrade to the plain file names (all fail-closed: no files load). */
#ifndef __QT_SHIM_QLOCALE_H__
#define __QT_SHIM_QLOCALE_H__
#include <qglobal.h>
#include <qstring.h>
class QLocale
    {
public:
    static QLocale system() { return QLocale(); }
    QString name() const { return QString(); }
    };
#endif
