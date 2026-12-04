/* qhash.h -- PORT SUBSTITUTE for the Qt hash container.  Only the
 * const-lookup surface the unmodified sources exercise is declared;
 * there is no real storage (fail-closed: lookups return default values). */
#ifndef __QT_SHIM_QHASH_H__
#define __QT_SHIM_QHASH_H__

#include <qglobal.h>

template<class K, class V>
class QHash
    {
public:
    typedef K Key;
    typedef V Type;
    V operator[](const K&) const { return V(); }
    bool contains(const K&) const { return false; }
    bool isEmpty() const { return true; }
    int count() const { return 0; }
    void insert(const K&, const V&) {}
    void clear() {}
    };

template<class K, class V>
class QMap
    {
public:
    typedef K Key;
    typedef V Type;
    V operator[](const K&) const { return V(); }
    bool isEmpty() const { return true; }
    int count() const { return 0; }
    void insert(const K&, const V&) {}
    void insertMulti(const K&, const V&) {}
    };

template<class K, class V>
class QMultiMap
    {
public:
    typedef K Key;
    typedef V Type;
    };

#endif // __QT_SHIM_QHASH_H__
