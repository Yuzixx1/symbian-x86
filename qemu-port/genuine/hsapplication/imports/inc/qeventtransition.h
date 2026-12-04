/* qeventtransition.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QEVENTTRANSITION_H__
#define __QT_SHIM_QEVENTTRANSITION_H__
#include <qglobal.h>
#include <qstatemachine.h>
#include <qevent.h>
class QEventTransition : public QAbstractTransition
    {
public:
    QEventTransition(QObject* aObject = 0, QEvent::Type aType = QEvent::None,
                     QState* aSource = 0)
        : QAbstractTransition(aSource), iObject(aObject), iType(aType) {}
protected:
    bool eventTest(QEvent* aEvent)
        { return aEvent && aEvent->type() == iType; }
private:
    QObject* iObject;
    QEvent::Type iType;
    };
#endif
