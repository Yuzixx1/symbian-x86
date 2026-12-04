/* hbparameterlengthlimiter.h -- PORT SUBSTITUTE for the Hb (Orbit) text
 * truncation helper, which is genuinely absent from this workspace (no
 * built runtime, no headers, no eabi .def).  No text bureau exists, so
 * arg() returns the template string unchanged (same recipe as the
 * genuine/caclient substitute). */
#ifndef __CASOFTWAREREGISTRY_SHIM_HBPARAMETERLENGTHLIMITER_H__
#define __CASOFTWAREREGISTRY_SHIM_HBPARAMETERLENGTHLIMITER_H__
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
    QString arg(double aArg) const
        { Q_UNUSED(aArg); return iStr; }
private:
    QString iStr;
    };

#endif // __CASOFTWAREREGISTRY_SHIM_HBPARAMETERLENGTHLIMITER_H__
