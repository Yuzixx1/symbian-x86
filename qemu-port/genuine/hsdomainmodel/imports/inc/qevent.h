/* qevent.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QEVENT_H__
#define __QT_SHIM_QEVENT_H__
#include <stub_any.h>
#include <qglobal.h>
#include <qnamespace.h>
class QEvent : virtual public StubAny
    {
public:
    enum Type
        {
        None = 0,
        ApplicationActivate = 121,
        ApplicationDeactivate = 122,
        Close = 19,
        KeyPress = 6,
        User = 1000, TouchBegin = 1001, TouchUpdate = 1002, TouchEnd = 1003, GraphicsSceneMousePress = 1004, GraphicsSceneMouseMove = 1005, GraphicsSceneMouseRelease = 1006
        };
    QEvent() : iType(None) {}
    QEvent(Type aType) : iType(aType) {}
    virtual ~QEvent() {}
    Type type() const { return iType; }
private:
    Type iType;
    };
class QKeyEvent : public QEvent
    {
public:
    QKeyEvent(Type aType, int aKey)
        : QEvent(aType), iKey(aKey) {}
    int key() const { return iKey; }
private:
    int iKey;
    };
#endif
