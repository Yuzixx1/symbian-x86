/* qeasingcurve.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QEASINGCURVE_H__
#define __QT_SHIM_QEASINGCURVE_H__
#include <stub_any.h>
#include <qglobal.h>
class QEasingCurve : virtual public StubAny
    {
public:
    enum Type
        {
        Linear = 0,
        InQuad = 1,
        OutQuad = 2,
        InOutQuad = 3,
        OutBack = 10
        };
    };
#endif
