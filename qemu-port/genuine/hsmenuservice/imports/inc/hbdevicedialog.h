/* hbdevicedialog.h -- PORT SUBSTITUTE for the absent Orbit device dialog
 * framework: declared, fail-closed (show() reports false). */
#ifndef __QT_SHIM_HBDEVICEDIALOG_H__
#define __QT_SHIM_HBDEVICEDIALOG_H__
#include <qglobal.h>
#include <qstring.h>
#include <qvariant.h>
#include <qobject.h>
class HbDeviceDialog
    {
public:
    HbDeviceDialog();
    ~HbDeviceDialog();
    bool show(const QString& aDeviceDialogUri, const QVariantMap& aParameters,
              QObject* aReceiver = 0, const char* aMember = 0);
    };
#endif
