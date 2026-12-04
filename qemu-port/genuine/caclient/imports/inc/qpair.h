/* qpair.h -- PORT SUBSTITUTE for the Qt pair type. */
#ifndef __CACLIENT_SHIM_QPAIR_H__
#define __CACLIENT_SHIM_QPAIR_H__

template<class T1, class T2>
struct QPair
    {
    T1 first;
    T2 second;
    QPair() : first(), second() {}
    QPair(const T1& aFirst, const T2& aSecond)
        : first(aFirst), second(aSecond) {}
    bool operator==(const QPair& aOther) const
        { return first == aOther.first && second == aOther.second; }
    };

#endif // __CACLIENT_SHIM_QPAIR_H__
