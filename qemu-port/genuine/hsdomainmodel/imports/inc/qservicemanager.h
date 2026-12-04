/* qservicemanager.h -- PORT SUBSTITUTE for the Qt Mobility service
 * framework (serviceframework package NOT in this workspace). */
#ifndef __QT_SHIM_QSERVICEMANAGER_H__
#define __QT_SHIM_QSERVICEMANAGER_H__
#include <qglobal.h>
#include <qmobilityglobal.h>
#include <qobject.h>
#include <qstring.h>
QTM_BEGIN_NAMESPACE
class QServiceManager : public QObject
    {
public:
    QServiceManager(QObject* aParent = 0) : QObject(aParent) {}
    bool addService(const QString&) { return false; }
    QObject* loadInterface(const QString&) { return 0; }
    };
QTM_END_NAMESPACE
#endif
