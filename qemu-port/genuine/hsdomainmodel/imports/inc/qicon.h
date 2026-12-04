/* qicon.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QICON_H__
#define __QT_SHIM_QICON_H__
#include <stub_any.h>
#include <qglobal.h>
class QIcon : virtual public StubAny
    {
public:
    QIcon() {}
    bool isNull() const { return true; }
    };
#endif
