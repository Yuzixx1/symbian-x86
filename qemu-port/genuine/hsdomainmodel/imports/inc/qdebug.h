/* qdebug.h -- PORT SUBSTITUTE: streams to RDebug::Printf, which is the
 * genuine EUSER debug port surface the genuine main.cpp installs a handler
 * for. */
#ifndef __QT_SHIM_QDEBUG_H__
#define __QT_SHIM_QDEBUG_H__
#include <stub_any.h>
#include <qglobal.h>
#include <qstring.h>
enum QtMsgType { QtDebugMsg, QtWarningMsg, QtCriticalMsg, QtFatalMsg };
typedef void (*QtMsgHandler)(QtMsgType, const char*);
QtMsgHandler qInstallMsgHandler(QtMsgHandler aHandler);
void qt_message_output(QtMsgType aType, const char* aMsg);

class QDebug : virtual public StubAny
    {
public:
    template<class T> QDebug& operator<<(const T&) { return *this; }
    QDebug& operator<<(const QString& aValue)
        { return put(aValue.toLocal8Bit()); }
    QDebug& operator<<(const char* aValue) { return put(aValue); }
    QDebug& operator<<(int aValue)
        { char buf[16]; int v = aValue; int n = 0;
          if (v < 0) { buf[n++] = '-'; v = -v; }
          char d[12]; int m = 0; do { d[m++] = char('0' + v % 10); v /= 10; }
          while (v); while (m) buf[n++] = d[--m]; buf[n] = 0;
          return put(buf); }
    QDebug& operator<<(bool aValue) { return put(aValue ? "true" : "false"); }
    QDebug& operator<<(void* aValue)
        { char buf[16]; unsigned v = (unsigned)(long)aValue; int n = 0;
          buf[n++] = '0'; buf[n++] = 'x';
          for (int i = 7; i >= 0; --i)
              { int d = (v >> (4 * i)) & 0xF;
                buf[n++] = d < 10 ? char('0' + d) : char('a' + d - 10); }
          buf[n] = 0; return put(buf); }
private:
    QDebug& put(const char* aValue);
    };
QDebug qDebug();
QDebug qWarning();
QDebug qCritical();
void qDebug(const char* aFormat, ...);
void qWarning(const char* aFormat, ...);
void qCritical(const char* aFormat, ...);
#endif
