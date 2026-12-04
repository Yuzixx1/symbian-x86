/* qobject.h -- PORT SUBSTITUTE for the Qt object base class.
 *
 * Q_OBJECT expands to the moc-generated declaration set (Qt 4.6 shape) so
 * the per-class moc symbols the genuine caclientu.def exports
 * (qt_metacall / qt_metacast / metaObject / getStaticMetaObject /
 * staticMetaObject) are real symbols of this image.  Their definitions
 * live in imports/caclient_moc.cpp, fail-closed; the build script places
 * the staticMetaObject data objects in .text so the PE2 data export stays
 * inside the code region, which e32read.py requires.  connect() records
 * nothing and always reports success: there is no event delivery
 * machinery to wire to.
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
    enum Call
        {
        InvokeMetaMethod,
        ReadProperty,
        WriteProperty,
        ResetProperty,
        QueryPropertyDesignable,
        QueryPropertyScriptable,
        QueryPropertyStored,
        QueryPropertyEditable,
        QueryPropertyUser,
        CreateInstance,
        IndexOfMethod,
        RegisterPropertyMetaType,
        RegisterMethodArgumentMetaType
        };
    const char* className() const { return "QObject"; }
    };

/* The genuine CaHandler hierarchy does not derive its handlers from
 * QObject in this port's substitute tree, so the static_cast of the real
 * Qt template would be ill-formed; a void* hop keeps the null-preserving
 * contract without inventing RTTI behaviour. */
template<class T>
inline T qobject_cast(QObject* aObject)
    { return aObject ? (T)(void*)aObject : T(0); }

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
    bool connect(void*, const char*, const QObject*, const char*)
        { return true; }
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
    void deleteLater() {}

    virtual void* qt_metacast(const char*) { return 0; }
    virtual int qt_metacall(QMetaObject::Call, int, void**) { return 0; }
    int receivers(const char*) const { return 0; }

protected:
    virtual bool eventFilter(QObject*, QEvent*) { return false; }
    void postEvent(QEvent*) {}
    virtual void connectNotify(const char*) {}
    virtual void disconnectNotify(const char*) {}

private:
    QObject* iParent;
    QMetaObject iMetaObject;
    };

/* moc-generated declaration set, Qt 4.6 shape.  staticMetaObject is
 * defined as a fail-closed zeroed object in .text by the build script's
 * generated asm (e32read.py requires every export target inside the code
 * region). */
#define Q_OBJECT \
public: \
    static const QMetaObject staticMetaObject; \
    virtual const QMetaObject* metaObject() const; \
    virtual void* qt_metacast(const char*); \
    virtual int qt_metacall(QMetaObject::Call, int, void**); \
    static const QMetaObject* getStaticMetaObject(); \
    static QString tr(const char*, const char* = 0) { return QString(); } \
    static QString trUtf8(const char*, const char* = 0) \
        { return QString(); } \
private:

#endif // __QT_SHIM_QOBJECT_H__
