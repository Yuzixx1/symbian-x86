/* qstring.h -- PORT SUBSTITUTE for the Qt string class.  Fixed-capacity,
 * allocation-free so the freestanding image needs no heap policy for string
 * concatenations; truncation is the fail-closed behaviour. */
#ifndef __QT_SHIM_QSTRING_H__
#define __QT_SHIM_QSTRING_H__
#include <stub_any.h>

#include <qglobal.h>
#include <qchar.h>

/* Fail-closed substitute: Qt's Latin-1 literal wrapper. */
class QLatin1String : public StubAny
    {
public:
    explicit QLatin1String(const char* aStr = "") : iStr(aStr) {}
    const char* latin1() const { return iStr; }
private:
    const char* iStr;
    };

class QString : public StubAny
    {
public:
    enum { Capacity = 512 };
    QString() : iLen(0) { iBuf[0] = 0; }
    QString(const char* aStr) { set(aStr); }
    QString(const QLatin1String& aStr) { set(aStr.latin1()); }
    QString(const QChar& aCh) { char c = aCh.toLatin1(); set(&c); }
    QString(const QString& aStr) : iLen(aStr.iLen)
        { for (int i = 0; i <= iLen; ++i) iBuf[i] = aStr.iBuf[i]; }
    QString& operator=(const QString& aStr)
        {
        if (this != &aStr)
            { iLen = aStr.iLen;
              for (int i = 0; i <= iLen; ++i) iBuf[i] = aStr.iBuf[i]; }
        return *this;
        }
    QString& operator=(const char* aStr) { set(aStr); return *this; }

    QString left(int aCount) const
        {
        QString r;
        if (aCount < 0) aCount = 0;
        if (aCount > iLen) aCount = iLen;
        r.set(iBuf, aCount);
        return r;
        }
    QString mid(int aPos) const
        {
        QString r;
        if (aPos < 0) aPos = 0;
        if (aPos < iLen) r.set(iBuf + aPos);
        return r;
        }
    int length() const { return iLen; }
    bool isEmpty() const { return iLen == 0; }
    const char* toLocal8Bit() const { return iBuf; }
    const char* toUtf8() const { return iBuf; }
    const char* constData() const { return iBuf; }
    const char* toAscii() const { return iBuf; }

    QString& operator+=(const QString& aStr)
        { append(aStr.iBuf, aStr.iLen); return *this; }
    QString& operator+=(const char* aStr)
        { append(aStr, qlen(aStr)); return *this; }

    bool operator==(const QString& aStr) const
        {
        if (aStr.iLen != iLen) return false;
        for (int i = 0; i < iLen; ++i)
            if (iBuf[i] != aStr.iBuf[i]) return false;
        return true;
        }
    bool operator==(const char* aStr) const { return *this == QString(aStr); }
    bool operator!=(const QString& aStr) const { return !(*this == aStr); }
    bool operator!=(const char* aStr) const { return !(*this == aStr); }

    static QString fromLatin1(const char* aStr) { return QString(aStr); }
    static QString number(int aValue);
    static QString number(long aValue);            /* TInt32 on __GCC32__ */
    static QString number(unsigned int aValue);
    static QString number(unsigned long aValue);   /* TUint32 on __GCC32__ */
    QChar at(int aPos) const
        { return QChar(aPos >= 0 && aPos < iLen ? iBuf[aPos] : 0); }
    QString& append(const QString& aStr) { return (*this) += aStr; }
    QString& append(const QChar& aCh)
        { char c = aCh.toLatin1(); append(&c, 1); return *this; }
    QString& append(const char* aStr) { return (*this) += aStr; }
    QString& arg(const QString& aArg)
        { Q_UNUSED(aArg); return *this; }   /* no substitution engine */
    QString& arg(double aValue)
        { Q_UNUSED(aValue); return *this; }
private:
    static int qlen(const char* aStr)
        { int n = 0; if (aStr) while (aStr[n]) ++n; return n; }
    void set(const char* aStr)
        { iLen = 0; if (aStr) { while (aStr[iLen] && iLen < Capacity - 1)
            { iBuf[iLen] = aStr[iLen]; ++iLen; } } iBuf[iLen] = 0; }
    void set(const char* aStr, int aCount)
        { if (aCount > Capacity - 1) aCount = Capacity - 1;
          for (int i = 0; i < aCount; ++i) iBuf[i] = aStr[i];
          iLen = aCount; iBuf[iLen] = 0; }
    void append(const char* aStr, int aCount)
        { for (int i = 0; i < aCount && iLen < Capacity - 1; ++i)
              iBuf[iLen++] = aStr[i];
          iBuf[iLen] = 0; }
    char iBuf[Capacity];
    int iLen;
    };

inline QString operator+(const QString& a, const QString& b)
    { QString r = a; r += b; return r; }
inline QString operator+(const char* a, const QString& b)
    { QString r = a; r += b; return r; }
inline QString operator+(const QString& a, const char* b)
    { QString r = a; r += b; return r; }

inline QString operator+(const QString& a, QLatin1String b)
    { QString r = a; r += b.latin1(); return r; }
inline QString operator+(QLatin1String a, const QString& b)
    { QString r = a.latin1(); r += b; return r; }
inline bool operator==(const char* a, const QString& b) { return b == a; }

#include <qstringlist.h>
#endif // __QT_SHIM_QSTRING_H__
