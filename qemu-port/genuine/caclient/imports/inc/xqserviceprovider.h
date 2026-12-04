/* xqserviceprovider.h -- PORT SUBSTITUTE for the XQService provider base
 * (the XQService framework is NOT in this workspace: no sources, no
 * headers, no eabi .def for xqservice/xqserviceutil -- verified by find).
 * Fail-closed: publishAll() publishes to nobody, async requests are
 * immediately completable no-ops. */
#ifndef __QT_SHIM_XQSERVICEPROVIDER_H__
#define __QT_SHIM_XQSERVICEPROVIDER_H__
#include <qglobal.h>
#include <qobject.h>
#include <qstring.h>
#include <qvariant.h>
class XQServiceProvider : public QObject
    {
public:
    XQServiceProvider(const char* aInterface, QObject* aParent = 0)
        : QObject(aParent), iInterface(aInterface) {}
    void publishAll() {}
    int setCurrentRequestAsync() { return 0; }
    bool completeRequest(int, const QVariant&) { return false; }
private:
    const char* iInterface;
    };
#endif
