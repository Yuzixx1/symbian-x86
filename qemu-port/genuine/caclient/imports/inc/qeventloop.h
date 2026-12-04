/* qeventloop.h -- PORT SUBSTITUTE (no event loop in this build; exec()
 * returns immediately). */
#ifndef __QT_SHIM_QEVENTLOOP_H__
#define __QT_SHIM_QEVENTLOOP_H__
#include <qglobal.h>
#include <qobject.h>
class QEventLoop : public QObject
    {
public:
    QEventLoop(QObject* aParent = 0) : QObject(aParent) {}
    int exec() { return 0; }
    void quit() {}
    };
#endif
