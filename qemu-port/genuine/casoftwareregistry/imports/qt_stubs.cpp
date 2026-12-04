// qt_stubs.cpp -- fail-closed bodies for the absent Qt runtime surface the
// unmodified casoftwareregistry sources name.  Qt (the oss.FCL.sf.mw.qt
// source clone), Orbit/Hb, QtMobility and XQService have no built runtime
// and no eabi .def anywhere in this workspace, so nothing here is imported:
// every body records nothing and returns a safe default.
#include <e32debug.h>   // RDebug::Printf (the genuine EUSER surface)
#include <qglobal.h>
#include <qstring.h>
#include <qdebug.h>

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

void qt_message_output(QtMsgType aType, const char* aMsg)
    {
    RDebug::Printf("[qt %d] %s", (int)aType, aMsg);
    }

QtMsgHandler qInstallMsgHandler(QtMsgHandler aHandler)
    {
    (void)aHandler;
    return 0;
    }

// --- qstring -------------------------------------------------------------
static void PrintDecimal(char* aBuf, int aValue)
    {
    int n = 0;
    if (aValue < 0) { aBuf[n++] = '-'; aValue = -aValue; }
    char d[12];
    int m = 0;
    do { d[m++] = char('0' + aValue % 10); aValue /= 10; } while (aValue);
    while (m) aBuf[n++] = d[--m];
    aBuf[n] = 0;
    }

QString QString::number(int aValue)
    {
    char buf[16];
    PrintDecimal(buf, aValue);
    return QString(buf);
    }

QString QString::number(long aValue)            /* TInt32 (TUid::iUid) */
    {
    char buf[16];
    PrintDecimal(buf, (int)aValue);
    return QString(buf);
    }

QString QString::number(unsigned int aValue)
    {
    char buf[16];
    PrintDecimal(buf, (int)aValue);
    return QString(buf);
    }

QString QString::number(unsigned long aValue)   /* TUint32 (RArray<TUid> iUid) */
    {
    char buf[16];
    PrintDecimal(buf, (int)aValue);
    return QString(buf);
    }
