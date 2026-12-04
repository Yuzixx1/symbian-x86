/* hbstyle.h -- PORT SUBSTITUTE for the absent Orbit style: parameter()
 * reports false so callers keep their genuine fallback path. */
#ifndef __QT_SHIM_HBSTYLE_H__
#define __QT_SHIM_HBSTYLE_H__
#include <qglobal.h>
#include <qstring.h>
class HbStyle
    {
public:
    HbStyle();
    ~HbStyle();
    bool parameter(const QString& aName, qreal& aRetValue) const;
    };
#endif
