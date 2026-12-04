/* qicon.h -- PORT SUBSTITUTE.  No raster machinery in this workspace: the
 * handle records nothing, isNull() is true, and the genuine code paths that
 * carry QIcon compile and fail closed. */
#ifndef __QT_SHIM_QICON_H__
#define __QT_SHIM_QICON_H__
#include <stub_any.h>
#include <qglobal.h>
#include <qstring.h>

class QPixmap;

class QIcon : virtual public StubAny
    {
public:
    QIcon() {}
    QIcon(const QPixmap&) {}
    QIcon(const QString&) {}
    bool isNull() const { return true; }
    };
#endif
