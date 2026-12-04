/* qicon.h -- PORT SUBSTITUTE: enum surface only (HbIcon::paint args). */
#ifndef __QT_SHIM_QICON_H__
#define __QT_SHIM_QICON_H__
#include <qglobal.h>
class QIcon
    {
public:
    enum Mode { Normal = 0, Disabled = 1, Active = 2, Selected = 3 };
    enum State { Off = 0, On = 1 };
    };
#endif
