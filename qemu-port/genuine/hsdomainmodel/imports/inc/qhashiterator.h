/* qhashiterator.h -- GENERATED fail-closed substitute (genuinely absent from this workspace). */
#ifndef __HS_STUB_QHASHITERATOR_H__
#define __HS_STUB_QHASHITERATOR_H__
#include <stub_any.h>
#include <qhash.h>
template<class K, class V> class QHashIterator {
public:
  QHashIterator(const QHash<K, V>&) {}
  bool hasNext() const { return false; }
  void next() {}
  const K& key() const { static K k; return k; }
  const V& value() const { static V v; return v; }
};

#endif // __HS_STUB_QHASHITERATOR_H__
