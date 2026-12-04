/* qapplication.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QAPPLICATION_H__
#define __QT_SHIM_QAPPLICATION_H__
#include <qglobal.h>
#include <qcoreapplication.h>
class QApplication : public QCoreApplication
    {
public:
    QApplication(int& argc, char* argv[]) : QCoreApplication(argc, argv) {}
    static void addLibraryPath(const QString&) {}
    static void setAttribute(int, bool = true) {}
    };
#endif
