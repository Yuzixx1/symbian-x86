/* hbiconanimationmanager.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_HBICONANIMATIONMANAGER_H__
#define __QT_SHIM_HBICONANIMATIONMANAGER_H__
#include <stub_any.h>
#include <qglobal.h>
#include <qstring.h>
class HbIconAnimationManager : virtual public StubAny
    {
public:
    static HbIconAnimationManager* global();
    bool addDefinitionFile(const QString&) { return false; }
    };
#endif
