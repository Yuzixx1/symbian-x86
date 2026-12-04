/* qobject.h -- PORT SUBSTITUTE for the Qt object base class.
 *
 * Q_OBJECT expands to nothing (no moc in this build); the image-local
 * "signals" the genuine sources emit are bodied fail-closed in
 * imports/hs_stubs.cpp.  connect() records nothing and always reports
 * success, since there is no event delivery machinery to wire to.
 */
#ifndef __QT_SHIM_QOBJECT_H__
#define __QT_SHIM_QOBJECT_H__
#include <stub_any.h>

#include <qglobal.h>
#include <qnamespace.h>
#include <qstring.h>
#include <qlist.h>

class QEvent;
class QObject;

class QMetaObject : virtual public StubAny
    {
public:
    const char* className() const { return "QObject"; }
    };

template<class T>
inline T qobject_cast(QObject* aObject)
    { return aObject ? static_cast<T>(aObject) : T(0); }

class QObject : virtual public StubAny
    {
public:
    explicit QObject(QObject* aParent = 0) : iParent(aParent) {}
    virtual ~QObject() {}

    static bool connect(const QObject*, const char*, const QObject*,
                        const char*, Qt::ConnectionType = Qt::AutoConnection)
        { return true; }
    static bool disconnect(const QObject*, const char*, const QObject*,
                           const char*) { return true; }
    bool connect(const char*, QObject*, const char*,
                 Qt::ConnectionType = Qt::AutoConnection) { return true; }
    template<class T1, class T2, class T3>
    bool connect(const T1&, const T2&, const T3&) { return true; }
    template<class T1, class T2, class T3, class T4>
    bool connect(const T1&, const T2&, const T3&, const T4&) { return true; }
    bool connect(void*, const char*, const QObject*, const char*) { return true; }
    template<class T1> bool disconnect(const T1&) { return true; }
    template<class T1, class T2, class T3>
    bool disconnect(const T1&, const T2&, const T3&) { return true; }
    template<class T1, class T2, class T3, class T4>
    bool disconnect(const T1&, const T2&, const T3&, const T4&) { return true; }
    template<class T1>
    void setAttribute(T1) {}
    template<class T1, class T2>
    void setAttribute(T1, T2) {}

    QObject* parent() const { return iParent; }
    void setParent(QObject* aParent) { iParent = aParent; }
    void installEventFilter(QObject*) {}
    void removeEventFilter(QObject*) {}
    QString objectName() const { return QString(); }
    void setObjectName(const QString&) {}
    const QMetaObject* metaObject() const { return &iMetaObject; }
    static QMetaObject staticMetaObject;
    void deleteLater() {}

    virtual void* qt_metacast(const char*) { return 0; }
    virtual int qt_metacall(int, int, void**) { return 0; }
protected:
    virtual bool eventFilter(QObject*, QEvent*) { return false; }
    void postEvent(QEvent*) {}

private:
    QObject* iParent;
    QMetaObject iMetaObject;
    };

#endif // __QT_SHIM_QOBJECT_H__
