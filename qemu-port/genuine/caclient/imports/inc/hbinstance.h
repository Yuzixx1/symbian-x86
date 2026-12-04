/* hbinstance.h -- PORT SUBSTITUTE for the Orbit instance. */
#ifndef __QT_SHIM_HBINSTANCE_H__
#define __QT_SHIM_HBINSTANCE_H__
#include <stub_any.h>
#include <qglobal.h>
#include <qlist.h>
#include <hbmainwindow.h>
class HbMainWindow;
class HbInstance : virtual public StubAny
    {
public:
    static HbInstance* instance();
    QList<HbMainWindow*>& allMainWindows() const;
    };
#define hbInstance HbInstance::instance()
#endif
