/* HbAbstractItemView -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_HBABSTRACTITEMVIEW_H__
#define __HS_STUB_HBABSTRACTITEMVIEW_H__
#include <stub_any.h>
#include <qstring.h>

class HbAbstractItemView : virtual public StubAny {
public:
    HbAbstractItemView() {}
    template<class T> HbAbstractItemView(const T&) {}
    template<class T1, class T2> HbAbstractItemView(const T1&, const T2&) {}
    template<class T1, class T2, class T3> HbAbstractItemView(const T1&, const T2&, const T3&) {}
    virtual ~HbAbstractItemView() {}
    enum SelectionMode { NoSelection = 0, SingleSelection = 1, MultiSelection = 2 };
};

#endif // __HS_STUB_HBABSTRACTITEMVIEW_H__
