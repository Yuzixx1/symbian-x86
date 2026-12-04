/* qsignaltransition.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QSIGNALTRANSITION_H__
#define __QT_SHIM_QSIGNALTRANSITION_H__
#include <qglobal.h>
#include <qstatemachine.h>
class QSignalTransition : public QAbstractTransition
    {
public:
    QSignalTransition(const QObject* aSender = 0, const char* aSignal = 0,
                      QState* aSource = 0)
        : QAbstractTransition(aSource), iSender(aSender), iSignal(aSignal) {}
private:
    const QObject* iSender;
    const char* iSignal;
    };
#endif
