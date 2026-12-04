/* hbnamespace.h -- PORT SUBSTITUTE for the absent Orbit namespace header
 * (hb sources are not in this workspace).  Only the roles/flags the genuine
 * hsmenuserviceprovider sources name are declared; the values are
 * placeholders (no Hb runtime exists to disagree with). */
#ifndef __QT_SHIM_HBNAMESPACE_H__
#define __QT_SHIM_HBNAMESPACE_H__
#include <qglobal.h>
#include <qnamespace.h>
namespace Hb
    {
    enum Role
        {
        IndexFeedbackRole = Qt::UserRole + 200   /* placeholder; no Hb runtime */
        };
    }
#endif
