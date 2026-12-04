/* qservicemanager.h -- PORT SUBSTITUTE for the Qt Mobility service
 * framework (serviceframework package NOT in this workspace). */
#ifndef __CACLIENT_SHIM_QSERVICEMANAGER_H__
#define __CACLIENT_SHIM_QSERVICEMANAGER_H__
#include <qglobal.h>
#include <qmobilityglobal.h>
#include <qobject.h>
#include <qstring.h>
#include <qlist.h>
#include "qservice.h"

QTM_BEGIN_NAMESPACE

class QServiceFilter
    {
public:
    QServiceFilter(const QString& aInterfaceName = QString())
        { Q_UNUSED(aInterfaceName); }
    QServiceFilter(const QServiceFilter&) {}
    QServiceFilter& operator=(const QServiceFilter&) { return *this; }
    ~QServiceFilter() {}
    void setServiceName(const QString&) {}
    void setCustomAttribute(const QString&, const QString&) {}
    };

class QServiceManager : public QObject
    {
public:
    QServiceManager(QObject* aParent = 0) : QObject(aParent) {}
    ~QServiceManager() {}
    bool addService(const QString&) { return false; }
    QObject* loadInterface(const QString&) { return 0; }
    QObject* loadInterface(const QServiceInterfaceDescriptor&) { return 0; }
    QList<QServiceInterfaceDescriptor> findInterfaces(
        const QServiceFilter&) const
        { return QList<QServiceInterfaceDescriptor>(); }
    };

QTM_END_NAMESPACE
#endif
