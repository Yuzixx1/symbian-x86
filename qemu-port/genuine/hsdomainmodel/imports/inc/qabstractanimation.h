/* QAbstractAnimation -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_QABSTRACTANIMATION_H__
#define __HS_STUB_QABSTRACTANIMATION_H__
#include <stub_any.h>
#include <qstring.h>

class QAbstractAnimation : virtual public StubAny {
public:
    QAbstractAnimation() {}
    template<class T> QAbstractAnimation(const T&) {}
    template<class T1, class T2> QAbstractAnimation(const T1&, const T2&) {}
    template<class T1, class T2, class T3> QAbstractAnimation(const T1&, const T2&, const T3&) {}
    virtual ~QAbstractAnimation() {}
    enum DeletionPolicy { KeepWhenStopped = 0, DeleteWhenStopped = 1 };
    enum Direction { Forward = 0, Backward = 1 };
    enum State { Stopped = 0, Running = 1, Paused = 2 };
};

#endif // __HS_STUB_QABSTRACTANIMATION_H__
