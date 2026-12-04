/* qtimer.h -- PORT SUBSTITUTE (never fires: there is no event loop). */
#ifndef __QT_SHIM_QTIMER_H__
#define __QT_SHIM_QTIMER_H__
#include <qglobal.h>
#include <qobject.h>
class QTimer : public QObject
    {
public:
    QTimer(QObject* aParent = 0) : QObject(aParent) {}
    void setInterval(int) {}
    void setSingleShot(bool) {}
    void start() {}
    void start(int) {}
    void stop() {}
    bool isActive() const { return false; }
    };
#endif
