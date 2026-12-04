/* qstatemachine.h -- PORT SUBSTITUTE for QStateMachine/QState/QFinalState/
 * QHistoryState.  start() is a no-op: there is no Qt event loop to drive
 * states, so the genuine machine is constructed and torn down only. */
#ifndef __QT_SHIM_QSTATEMACHINE_H__
#define __QT_SHIM_QSTATEMACHINE_H__
#include <qglobal.h>
#include <qobject.h>
#include <qlist.h>
#include <qevent.h>
class QState;
class QAbstractTransition : public QObject
    {
public:
    QAbstractTransition(QState* aSource = 0) : QObject(0), iSource(aSource) {}
    QState* sourceState() const { return iSource; }
    QState* targetState() const { return iTarget; }
    void setTargetState(QState* aTarget) { iTarget = aTarget; }
protected:
    virtual bool eventTest(QEvent*) { return false; }
private:
    QState* iSource;
    QState* iTarget;
    };
class QState : public QObject
    {
public:
    enum ChildMode { ExclusiveStates = 0, ParallelStates = 1 };
    QState(QState* aParent = 0) : QObject(aParent), iChildMode(ExclusiveStates) {}
    QState(ChildMode aMode, QState* aParent = 0)
        : QObject(aParent), iChildMode(aMode) {}
    void addState(QState* aState) { iChildren.append(aState); }
    QAbstractTransition* addTransition(QAbstractTransition* aTransition)
        { iTransitions.append(aTransition); return aTransition; }
    QAbstractTransition* addTransition(const QObject*, const char*, QState* aTarget)
        { QAbstractTransition* t = new QAbstractTransition(this);
          t->setTargetState(aTarget); return addTransition(t); }
    void setInitialState(QState* aState) { iInitial = aState; }
    QState* initialState() const { return iInitial; }
protected:
    virtual bool eventTest(QEvent*) { return false; }
private:
    ChildMode iChildMode;
    QState* iInitial;
    QList<QState*> iChildren;
    QList<QAbstractTransition*> iTransitions;
    };
class QFinalState : public QState
    {
public:
    QFinalState(QState* aParent = 0) : QState(aParent) {}
    };
class QHistoryState : public QState
    {
public:
    QHistoryState(QState* aParent = 0) : QState(aParent), iDefault(0) {}
    void setDefaultState(QState* aState) { iDefault = aState; }
    QState* defaultState() const { return iDefault; }
private:
    QState* iDefault;
    };
class QStateMachine : public QState
    {
public:
    QStateMachine(QObject* aParent = 0) : QState(0), iRunning(false)
        { setParent(aParent); }
    void start() { iRunning = true; }
    void stop() { iRunning = false; }
    bool isRunning() const { return iRunning; }
    void postEvent(QEvent*) {}
private:
    bool iRunning;
    };
#endif
