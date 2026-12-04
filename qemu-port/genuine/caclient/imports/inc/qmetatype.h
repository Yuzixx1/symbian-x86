/* qmetatype.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QMETATYPE_H__
#define __QT_SHIM_QMETATYPE_H__
#include <stub_any.h>
#include <qglobal.h>
class QMetaType : virtual public StubAny
    {
public:
    enum Type { UnknownType = 0 };
    };

/* Qt4 qRegisterMetaType<T>(name): there is no meta machinery to register
 * with, so this records nothing and reports success. */
template<class T> int qRegisterMetaType(const char* /*aTypeName*/)
    { return 0; }
template<class T> int qRegisterMetaType()
    { return 0; }
#endif
