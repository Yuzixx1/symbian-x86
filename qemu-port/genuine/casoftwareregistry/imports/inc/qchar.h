/* qchar.h -- PORT SUBSTITUTE: the QChar surface the genuine
 * casoftwareregistry sources use (QChar('A' + i), QChar(drive), comparison).
 * TChar (the genuine e32 character type, unsigned) converts by value. */
#ifndef __QT_SHIM_QCHAR_H__
#define __QT_SHIM_QCHAR_H__
#include <qglobal.h>
#include <e32std.h>

class QChar
    {
public:
    QChar(char aCh = 0) : iCh(aCh) {}
    QChar(TChar aCh) : iCh(static_cast<char>(TUint(aCh) & 0xFF)) {}
    QChar toUpper() const
        { char c = iCh; if (c >= 'a' && c <= 'z') c -= 'a' - 'A'; return QChar(c); }
    char toLatin1() const { return iCh; }
    operator char() const { return iCh; }
    bool operator==(const QChar& aOther) const { return iCh == aOther.iCh; }
    bool operator!=(const QChar& aOther) const { return iCh != aOther.iCh; }
private:
    char iCh;
    };
#endif
