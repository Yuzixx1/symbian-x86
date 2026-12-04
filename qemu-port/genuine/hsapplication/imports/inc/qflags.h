/* qflags.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QFLAGS_H__
#define __QT_SHIM_QFLAGS_H__
#include <qglobal.h>
template<class E>
class QFlags
    {
public:
    QFlags(E aValue = E(0)) : iValue(int(aValue)) {}
    QFlags(int aValue) : iValue(aValue) {}
    operator int() const { return iValue; }
    bool operator&(int aMask) const { return (iValue & aMask) != 0; }
private:
    int iValue;
    };
#define Q_DECLARE_FLAGS(Flags, Enum) typedef QFlags<Enum> Flags;
#define Q_DECLARE_OPERATORS_FOR_FLAGS(Flags)
#define Q_IN_CLASS_ENUM

#endif
