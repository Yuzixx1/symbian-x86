/* qkeyeventtransition.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QKEYEVENTTRANSITION_H__
#define __QT_SHIM_QKEYEVENTTRANSITION_H__
#include <qglobal.h>
#include <qeventtransition.h>
class QKeyEventTransition : public QEventTransition
    {
public:
    QKeyEventTransition(QObject* aObject, QEvent::Type aType, int aKey,
                        QState* aSource = 0)
        : QEventTransition(aObject, aType, aSource), iKey(aKey) {}
private:
    int iKey;
    };
#endif
