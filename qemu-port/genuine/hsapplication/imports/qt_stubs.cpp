// qt_stubs.cpp -- fail-closed bodies for the Qt/Hb/QtMobility substitute
// surface declared in imports/inc/.  These implement no Qt behaviour: the
// Qt/Hb/QtMobility/XQService runtimes are not in this workspace, so the
// genuine hsapplication sources run against logged no-ops that return safe
// defaults.  Debug output goes through RDebug::Printf (genuine EUSER),
// which is the surface the genuine main.cpp's message handler also uses.
#include <qdebug.h>
#include <qdir.h>
#include <qfileinfo.h>
#include <hbapplication.h>
#include <hbinstance.h>
#include <hbiconanimationmanager.h>
#include <qservicemanager.h>
#include <e32debug.h>

// -- QtMobility service framework (no server exists: fail-closed) ----------

namespace QtMobility
    {
bool QServiceManager::addService(const QString&)
    {
    return false;       // no service registry is wired here
    }

QObject* QServiceManager::loadInterface(const QString&)
    {
    return 0;           // no state plugins can load without the framework
    }
    }

// -- QDebug ----------------------------------------------------------------

QtMsgHandler qInstallMsgHandler(QtMsgHandler aHandler)
    {
    return aHandler;    // never invoked: no Qt event machinery exists here
    }

void qt_message_output(QtMsgType, const char* aMsg)
    {
    RDebug::Printf("[HS] %s\n", aMsg);
    }

QDebug& QDebug::put(const char* aValue)
    {
    RDebug::Printf("[HS] %s\n", aValue);
    return *this;
    }

QDebug qDebug() { return QDebug(); }
QDebug qWarning() { return QDebug(); }
QDebug qCritical() { return QDebug(); }

void qDebug(const char* aFormat, ...)
    {
    RDebug::Printf("[HS] %s\n", aFormat);
    }

// -- QDir / QFileInfo -------------------------------------------------------

QFileInfoList QDir::drives()
    {
    QFileInfoList none;
    return none;        // no fileserver drive enumeration is wired here
    }

QStringList QDir::entryList(int) const
    {
    QStringList none;
    return none;
    }

QFileInfoList QDir::entryInfoList(int) const
    {
    QFileInfoList none;
    return none;
    }

QFileInfoList QDir::entryInfoList(const QStringList&) const
    {
    QFileInfoList none;
    return none;
    }

QString QFileInfo::fileName() const
    {
    QString name;
    int last = -1;
    const char* p = iPath.toLocal8Bit();
    for (int i = 0; p && p[i]; ++i)
        if (p[i] == '/' || p[i] == '\\') last = i;
    if (last >= 0 && p[last + 1]) name = p + last + 1;
    return name;
    }

// -- Hb ---------------------------------------------------------------------

HbActivityManager* HbApplication::activityManager() const { return 0; }

static HbInstance sHbInstance;
static QList<HbMainWindow*> sHbMainWindows;

HbInstance* HbInstance::instance() { return &sHbInstance; }

QList<HbMainWindow*>& HbInstance::allMainWindows() const
    { return sHbMainWindows; }

static HbIconAnimationManager sHbIconAnimationManager;

HbIconAnimationManager* HbIconAnimationManager::global()
    { return &sHbIconAnimationManager; }
