/* qstring.h -- PORT SUBSTITUTE for the Qt string class.  Fixed-capacity,
 * allocation-free so the freestanding image needs no heap policy for string
 * concatenations; truncation is the fail-closed behaviour.  The method
 * surface is the one the unmodified genuine caclient sources exercise. */
#ifndef __QT_SHIM_QSTRING_H__
#define __QT_SHIM_QSTRING_H__
#include <stub_any.h>

#include <qglobal.h>
#include <qnamespace.h>

/* Fail-closed substitute: Qt's Latin-1 literal wrapper. */
class QLatin1String : virtual public StubAny
    {
public:
    explicit QLatin1String(const char* aStr = "") : iStr(aStr) {}
    const char* latin1() const { return iStr; }
private:
    const char* iStr;
    };

/* Qt's single-character value; the menu icon utility names QChar('.') and
 * friends. */
class QChar : virtual public StubAny
    {
public:
    QChar(char aCh) : iCh(aCh) {}
    QChar(int aCh) : iCh(char(aCh)) {}
    char toLatin1() const { return iCh; }
    char toAscii() const { return iCh; }
    operator char() const { return iCh; }
    bool operator==(const QChar& aOther) const { return iCh == aOther.iCh; }
    bool operator!=(const QChar& aOther) const { return iCh != aOther.iCh; }
private:
    char iCh;
    };

class QString : virtual public StubAny
    {
public:
    enum { Capacity = 512 };
    QString() : iLen(0), iNull(true) { iBuf[0] = 0; }
    QString(const char* aStr) : iLen(0), iNull(aStr == 0) { set(aStr); }
    QString(const QLatin1String& aStr) : iLen(0), iNull(false)
        { set(aStr.latin1()); }
    explicit QString(const QChar& aCh) : iLen(0), iNull(false)
        { iBuf[0] = aCh.toLatin1(); iBuf[1] = 0; iLen = 1; }
    QString(const QString& aStr) : StubAny(aStr), iLen(aStr.iLen),
        iNull(aStr.iNull)
        { for (int i = 0; i <= iLen; ++i) iBuf[i] = aStr.iBuf[i]; }
    QString& operator=(const QString& aStr)
        {
        if (this != &aStr)
            { iLen = aStr.iLen; iNull = aStr.iNull;
              for (int i = 0; i <= iLen; ++i) iBuf[i] = aStr.iBuf[i]; }
        return *this;
        }
    QString& operator=(const char* aStr) { iNull = (aStr == 0); set(aStr); return *this; }

    int length() const { return iLen; }
    int size() const { return iLen; }
    int count() const { return iLen; }
    bool isEmpty() const { return iLen == 0; }
    bool isNull() const { return iNull && iLen == 0; }
    void clear() { iLen = 0; iNull = true; iBuf[0] = 0; }
    const char* toLocal8Bit() const { return iBuf; }
    const char* toUtf8() const { return iBuf; }
    const char* toAscii() const { return iBuf; }
    const char* toLatin1() const { return iBuf; }
    const char* constData() const { return iBuf; }
    const char* data() const { return iBuf; }

    QChar at(int aIndex) const
        { return QChar(aIndex >= 0 && aIndex < iLen ? iBuf[aIndex] : 0); }
    QString left(int aCount) const
        {
        QString r;
        if (aCount < 0) aCount = 0;
        if (aCount > iLen) aCount = iLen;
        r.set(iBuf, aCount);
        return r;
        }
    QString right(int aCount) const
        {
        QString r;
        if (aCount < 0) aCount = 0;
        if (aCount > iLen) aCount = iLen;
        r.set(iBuf + iLen - aCount, aCount);
        return r;
        }
    QString mid(int aPos, int aCount = -1) const
        {
        QString r;
        if (aPos < 0) aPos = 0;
        if (aPos < iLen) r.set(iBuf + aPos,
                               aCount < 0 || aPos + aCount > iLen
                               ? iLen - aPos : aCount);
        return r;
        }

    bool contains(const QString& aStr) const
        { return indexOf(aStr) >= 0; }
    bool contains(const QChar& aCh) const
        { return indexOf(aCh) >= 0; }
    int indexOf(const QString& aStr, int aFrom = 0) const
        {
        int n = qlen(aStr.iBuf);
        if (n == 0 || n > iLen) return -1;
        for (int i = aFrom; i + n <= iLen; ++i)
            {
            int j = 0;
            while (j < n && iBuf[i + j] == aStr.iBuf[j]) ++j;
            if (j == n) return i;
            }
        return -1;
        }
    int indexOf(const QChar& aCh, int aFrom = 0) const
        {
        for (int i = aFrom; i < iLen; ++i)
            if (iBuf[i] == aCh.toLatin1()) return i;
        return -1;
        }
    bool startsWith(const QString& aStr) const
        {
        int n = qlen(aStr.iBuf);
        if (n > iLen) return false;
        for (int i = 0; i < n; ++i)
            if (iBuf[i] != aStr.iBuf[i]) return false;
        return true;
        }
    bool endsWith(const QString& aStr,
                  Qt::CaseSensitivity = Qt::CaseSensitive) const
        {
        int n = qlen(aStr.iBuf);
        if (n > iLen) return false;
        for (int i = 0; i < n; ++i)
            if (iBuf[iLen - n + i] != aStr.iBuf[i]) return false;
        return true;
        }

    QString& operator+=(const QString& aStr)
        { append(aStr.iBuf, aStr.iLen); return *this; }
    QString& operator+=(const char* aStr)
        { append(aStr, qlen(aStr)); return *this; }
    QString& operator+=(const QChar& aCh)
        { char c = aCh.toLatin1(); append(&c, 1); return *this; }
    void append(const QString& aStr) { *this += aStr; }
    void append(const char* aStr) { *this += aStr; }
    void append(const QChar& aCh) { *this += aCh; }
    void prepend(const QString& aStr)
        { QString r = aStr; r += *this; *this = r; }
    void insert(int aPos, const QString& aStr)
        {
        if (aPos < 0 || aPos > iLen) return;
        QString r = left(aPos) + aStr + mid(aPos);
        *this = r;
        }
    void remove(int aPos, int aCount)
        {
        if (aPos < 0 || aPos >= iLen) return;
        if (aCount < 0 || aPos + aCount > iLen) aCount = iLen - aPos;
        QString r = left(aPos) + mid(aPos + aCount);
        *this = r;
        }
    QString toLower() const
        {
        QString r = *this;
        for (int i = 0; i < r.iLen; ++i)
            if (r.iBuf[i] >= 'A' && r.iBuf[i] <= 'Z')
                r.iBuf[i] = char(r.iBuf[i] - 'A' + 'a');
        return r;
        }
    QString toUpper() const
        {
        QString r = *this;
        for (int i = 0; i < r.iLen; ++i)
            if (r.iBuf[i] >= 'a' && r.iBuf[i] <= 'z')
                r.iBuf[i] = char(r.iBuf[i] - 'a' + 'A');
        return r;
        }

    int toInt(bool* aOk = 0, int aBase = 10) const
        {
        long v = 0;
        bool neg = false, any = false;
        const char* p = iBuf;
        if (*p == '-') { neg = true; ++p; }
        if (aBase == 16 && p[0] == '0' && (p[1] == 'x' || p[1] == 'X'))
            p += 2;
        while (*p)
            {
            int d;
            if (*p >= '0' && *p <= '9') d = *p - '0';
            else if (*p >= 'a' && *p <= 'f') d = *p - 'a' + 10;
            else if (*p >= 'A' && *p <= 'F') d = *p - 'A' + 10;
            else break;
            if (d >= aBase) break;
            v = v * aBase + d;
            any = true;
            ++p;
            }
        if (aOk) *aOk = any;
        return int(neg ? -v : v);
        }
    QString& setNum(long aValue, int aBase = 10)
        {
        iLen = 0;
        iNull = false;
        if (aValue < 0 && aBase == 10)
            { iBuf[iLen++] = '-'; aValue = -aValue; }
        char d[24];
        int m = 0;
        do { int r = int(aValue % aBase);
             d[m++] = char(r < 10 ? '0' + r : 'a' + r - 10);
             aValue /= aBase; } while (aValue);
        while (m) iBuf[iLen++] = d[--m];
        iBuf[iLen] = 0;
        return *this;
        }
    QString& setNum(int aValue, int aBase = 10)
        { return setNum(long(aValue), aBase); }
    QString& setNum(unsigned int aValue, int aBase = 10)
        { return setNum(long(aValue), aBase); }
    QString& arg(int aValue)
        { QString n; n.setNum(aValue); return arg(n); }
    QString& arg(const QString& aText)
        {
        /* replace the lowest-numbered %N place marker */
        for (int n = 1; n <= 99; ++n)
            {
            QString marker("%");
            marker += QString().setNum(n);
            int p = indexOf(marker);
            if (p >= 0)
                {
                QString r = left(p) + aText
                          + mid(p + marker.length());
                *this = r;
                return *this;
                }
            }
        return *this;
        }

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
    bool operator<(const QString& aStr) const
        {
        int n = iLen < aStr.iLen ? iLen : aStr.iLen;
        for (int i = 0; i < n; ++i)
            { if (iBuf[i] != aStr.iBuf[i]) return iBuf[i] < aStr.iBuf[i]; }
        return iLen < aStr.iLen;
        }
    bool operator>(const QString& aStr) const { return aStr < *this; }

    static QString number(double aValue, char /*aFmt*/ = 'g',
                          int /*aPrec*/ = 6)
        {
        /* freestanding substitute: integer-truncated decimal text */
        bool neg = aValue < 0;
        if (neg) aValue = -aValue;
        long v = long(aValue);
        QString r;
        r.setNum(v);
        if (neg && (v != 0 || aValue > 0))
            r.prepend(QString("-"));
        return r;
        }
    static QString number(long aValue, int aBase = 10)
        { QString r; r.setNum(aValue, aBase); return r; }
    static QString number(int aValue, int aBase = 10)
        { QString r; r.setNum(aValue, aBase); return r; }
    static QString number(unsigned int aValue, int aBase = 10)
        { QString r; r.setNum(aValue, aBase); return r; }
    static QString fromLatin1(const char* aStr) { return QString(aStr); }
    static QString fromUtf8(const char* aStr) { return QString(aStr); }
    static QString fromAscii(const char* aStr) { return QString(aStr); }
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
    bool iNull;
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
inline QString operator+(const QString& a, const QChar& b)
    { QString r = a; r += b; return r; }
inline QString operator+(const QChar& a, const QString& b)
    { QString r(a); r += b; return r; }
inline bool operator==(const char* a, const QString& b) { return b == a; }

#endif // __QT_SHIM_QSTRING_H__
