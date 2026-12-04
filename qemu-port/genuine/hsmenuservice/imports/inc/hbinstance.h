/* hbinstance.h -- PORT SUBSTITUTE for the Orbit instance (Hb genuinely
 * absent).  style() returns a static HbStyle whose parameter() reports
 * false, so the genuine ctor fallback (fixed 55x55 icon size) runs. */
#ifndef __QT_SHIM_HBINSTANCE_H__
#define __QT_SHIM_HBINSTANCE_H__
#include <qglobal.h>
#include <qlist.h>
#include <hbstyle.h>
class HbMainWindow;
class HbInstance
    {
public:
    static HbInstance* instance();
    QList<HbMainWindow*>& allMainWindows() const;
    HbStyle* style() const;
    };
#define hbInstance HbInstance::instance()
#endif
