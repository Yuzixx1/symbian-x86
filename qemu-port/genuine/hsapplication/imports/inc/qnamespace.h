/* qnamespace.h -- PORT SUBSTITUTE for the Qt namespace header. */
#ifndef __QT_SHIM_QNAMESPACE_H__
#define __QT_SHIM_QNAMESPACE_H__

#include <qglobal.h>

namespace Qt
    {
    enum ConnectionType
        {
        AutoConnection = 0,
        QueuedConnection = 2
        };
    enum Key
        {
        Key_Escape = 0x01000000,
        Key_Home = 0x01000010,
        Key_No = 0x1000000 + 0x0057   // distinct placeholder; no Qt runtime
        };
    enum Orientation
        {
        Vertical = 0,
        Horizontal = 1
        };
    enum ItemSelectionMode
        {
        IntersectsItemShape = 1
        };
    }

#endif // __QT_SHIM_QNAMESPACE_H__
