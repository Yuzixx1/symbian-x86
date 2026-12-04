/* hbparameterlengthlimiter.h -- PORT SUBSTITUTE: the Hb text-truncation
 * helper is an absent-orbit class; arg() returns the input unchanged (no
 * text bureau available). */
#ifndef __CACLIENT_SHIM_HBPARAMETERLENGTHLIMITER_H__
#define __CACLIENT_SHIM_HBPARAMETERLENGTHLIMITER_H__
#include <qglobal.h>
#include <qstring.h>

class HbParameterLengthLimiter
    {
public:
    HbParameterLengthLimiter(const QString& aString) : iStr(aString) {}
    QString arg(const QString& aArg) const
        { Q_UNUSED(aArg); return iStr; }
    QString arg(const QString& aA, const QString& aB) const
        { Q_UNUSED(aA); Q_UNUSED(aB); return iStr; }
    QString arg(int aArg) const
        { Q_UNUSED(aArg); return iStr; }
private:
    QString iStr;
    };

#endif // __CACLIENT_SHIM_HBPARAMETERLENGTHLIMITER_H__
