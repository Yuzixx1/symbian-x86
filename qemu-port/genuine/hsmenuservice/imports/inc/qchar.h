/* qchar.h -- PORT SUBSTITUTE: the minimal QChar surface the genuine
 * hsmenuserviceprovider sources use (QString::at().toUpper()). */
#ifndef __QT_SHIM_QCHAR_H__
#define __QT_SHIM_QCHAR_H__
#include <qglobal.h>
class QChar
    {
public:
    QChar(char aCh = 0) : iCh(aCh) {}
    QChar toUpper() const
        { char c = iCh; if (c >= 'a' && c <= 'z') c -= 'a' - 'A'; return QChar(c); }
    char toLatin1() const { return iCh; }
    operator char() const { return iCh; }
private:
    char iCh;
    };
#endif
