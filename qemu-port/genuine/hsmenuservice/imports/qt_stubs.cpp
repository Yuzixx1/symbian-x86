// qt_stubs.cpp -- fail-closed bodies for the absent Qt/Hb/QtMobility runtime
// surface the unmodified hsmenuserviceprovider sources name.  Qt (the
// oss.FCL.sf.mw.qt source clone), Orbit/Hb and QtMobility have no built
// runtime and no eabi .def anywhere in this workspace, so nothing here is
// imported: every body records nothing and returns a safe default.
#include <e32debug.h>   // RDebug::Printf (the genuine EUSER surface)
#include <qglobal.h>
#include <qstring.h>
#include <qdebug.h>
#include <hbicon.h>
#include <hbdevicedialog.h>
#include <hbstyle.h>
#include <hbinstance.h>
#include <hbmainwindow.h>

// --- qdebug --------------------------------------------------------------
// Streams to RDebug::Printf (the genuine EUSER debug port surface).
QDebug& QDebug::put(const char* aValue)
    {
    RDebug::Printf("%s", aValue);
    return *this;
    }

QDebug qDebug() { return QDebug(); }
QDebug qWarning() { return QDebug(); }
QDebug qCritical() { return QDebug(); }

void qDebug(const char* aFormat, ...)
    {
    RDebug::Printf("%s", aFormat);
    }

void qWarning(const char* aFormat, ...)
    {
    RDebug::Printf("%s", aFormat);
    }

void qCritical(const char* aFormat, ...)
    {
    RDebug::Printf("%s", aFormat);
    }

QtMsgHandler qInstallMsgHandler(QtMsgHandler aHandler)
    {
    (void)aHandler;
    return 0;
    }

void qt_message_output(QtMsgType aType, const char* aMsg)
    {
    RDebug::Printf("[qt %d] %s", (int)aType, aMsg);
    }

// --- qstring -------------------------------------------------------------
QString QString::number(int aValue)
    {
    char buf[16];
    int v = aValue;
    int n = 0;
    if (v < 0) { buf[n++] = '-'; v = -v; }
    char d[12];
    int m = 0;
    do { d[m++] = char('0' + v % 10); v /= 10; } while (v);
    while (m) buf[n++] = d[--m];
    buf[n] = 0;
    return QString(buf);
    }

// --- Hb (genuinely absent: fail-closed) -----------------------------------
HbIcon::HbIcon() {}
HbIcon::HbIcon(const QString& aIconName) : iIconName(aIconName) {}
HbIcon::HbIcon(const HbIcon& aOther) : iIconName(aOther.iIconName) {}
HbIcon& HbIcon::operator=(const HbIcon& aOther)
    { iIconName = aOther.iIconName; return *this; }
HbIcon::~HbIcon() {}
void HbIcon::setSize(const QSizeF& aSize) { iSize = aSize; }
QSizeF HbIcon::size() const { return iSize; }
void HbIcon::addProportionalBadge(Qt::Alignment, const HbIcon&, const QSizeF&) {}
void HbIcon::paint(QPainter*, const QRectF&, Qt::AspectRatioMode,
                   Qt::Alignment, QIcon::Mode, QIcon::State) const {}
bool HbIcon::isNull() const { return iIconName.isEmpty(); }

HbDeviceDialog::HbDeviceDialog() {}
HbDeviceDialog::~HbDeviceDialog() {}
bool HbDeviceDialog::show(const QString&, const QVariantMap&, QObject*,
                          const char*)
    {
    return false;
    }

HbStyle::HbStyle() {}
HbStyle::~HbStyle() {}
bool HbStyle::parameter(const QString&, qreal&) const { return false; }

// hbInstance->style() must yield a usable HbStyle* so the genuine ctor's
// fallback path (parameter() == false -> fixed 55x55 size) runs unchanged.
static HbStyle sHbStyle;
QList<HbMainWindow*> sHbMainWindowList;
HbInstance* HbInstance::instance()
    {
    static HbInstance theInstance;
    return &theInstance;
    }

HbStyle* HbInstance::style() const
    {
    return &sHbStyle;
    }

QList<HbMainWindow*>& HbInstance::allMainWindows() const
    {
    return sHbMainWindowList;
    }
