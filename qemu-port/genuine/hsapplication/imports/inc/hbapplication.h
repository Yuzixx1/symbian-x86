/* hbapplication.h -- PORT SUBSTITUTE for the Orbit/Hb application class.
 * Orbit (hbapplication et al) is NOT in this workspace: no sources, no
 * headers, no eabi .def (verified by find).  Declares only what the
 * unmodified hsapplication sources name. */
#ifndef __QT_SHIM_HBAPPLICATION_H__
#define __QT_SHIM_HBAPPLICATION_H__
#include <qglobal.h>
#include <qapplication.h>
class HbActivityManager;
namespace Hb
    {
    enum SplashBehavior
        {
        DefaultSplashScreen = 0,
        NoSplash = 1
        };
    }
class HbApplication : public QApplication
    {
public:
    HbApplication(int& aArgc, char* aArgv[],
                  Hb::SplashBehavior = Hb::NoSplash)
        : QApplication(aArgc, aArgv) {}
    int exec() { return 0; }
    HbActivityManager* activityManager() const;
    };
#endif
