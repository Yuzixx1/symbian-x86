/* qmap.h -- PORT SUBSTITUTE for the Qt map container: the genuine caclient
 * headers use QMap only as a returned value type; no member is called by the
 * hsmenuserviceprovider sources, so a minimal fail-closed surface suffices. */
#ifndef __QT_SHIM_QMAP_H__
#define __QT_SHIM_QMAP_H__
#include <stub_any.h>
#include <qglobal.h>
template<class K, class V>
class QMap : public StubAny
    {
public:
    typedef K Key;
    typedef V Type;
    V value(const K&) const { return V(); }
    bool contains(const K&) const { return false; }
    bool isEmpty() const { return true; }
    int count() const { return 0; }
    void insert(const K&, const V&) {}
    void clear() {}
    };
#endif
