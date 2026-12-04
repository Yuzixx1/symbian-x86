/* qthread.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QTHREAD_H__
#define __QT_SHIM_QTHREAD_H__
#include <qglobal.h>
#include <qobject.h>
class QThread : public QObject
    {
public:
    QThread(QObject* aParent = 0) : QObject(aParent) {}
    void quit() {}
    void start() {}
    bool wait(unsigned long = 0xffffffffUL) { return true; }
    };
#endif
