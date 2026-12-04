/* qcoreapplication.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QCOREAPPLICATION_H__
#define __QT_SHIM_QCOREAPPLICATION_H__
#include <qglobal.h>
#include <qobject.h>
#include <qstringlist.h>
class QTranslator;
class QCoreApplication : public QObject
    {
public:
    QCoreApplication(int& argc, char* argv[]) : QObject(0) {}
    static QCoreApplication* instance() { return 0; }
    static void addLibraryPath(const QString&) {}
    virtual int exec() { return 0; }
    static void quit() {}
    bool installTranslator(QTranslator*) { return true; }
    void removeTranslator(QTranslator*) {}
    void installEventFilterPublic(QObject* aFilter) { installEventFilter(aFilter); }
    };
#define qApp QCoreApplication::instance()
#endif
