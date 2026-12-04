/* hbinstance.h -- PORT SUBSTITUTE for the Orbit instance. */
#ifndef __QT_SHIM_HBINSTANCE_H__
#define __QT_SHIM_HBINSTANCE_H__
#include <qglobal.h>
#include <qlist.h>
#include <qapplication.h>
#include <hbmainwindow.h>
class HbMainWindow;
class HbInstance
    {
public:
    static HbInstance* instance();
    QList<HbMainWindow*>& allMainWindows() const;
    };
#define hbInstance HbInstance::instance()
#endif
