/* QSystemNetworkInfo -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_QSYSTEMNETWORKINFO_H__
#define __HS_STUB_QSYSTEMNETWORKINFO_H__
#include <stub_any.h>
#include <qstring.h>

class QSystemNetworkInfo : virtual public StubAny {
public:
    QSystemNetworkInfo() {}
    template<class T> QSystemNetworkInfo(const T&) {}
    template<class T1, class T2> QSystemNetworkInfo(const T1&, const T2&) {}
    template<class T1, class T2, class T3> QSystemNetworkInfo(const T1&, const T2&, const T3&) {}
    virtual ~QSystemNetworkInfo() {}
    typedef int NetworkMode; typedef int NetworkStatus;
    enum { WlanMode = 0, GsmMode, CdmaMode, WcdmaMode, EthernetMode, UnknownMode = 0, Connected = 1, HomeNetwork = 2 };
    enum { NetworkName = 0 };
    enum { UndefinedStatus = 0, NoNetworkAvailable, EmergencyCallsOnly, Registered, Roaming };
    static StubAny& networkName() { static StubAny s; return s; }
    static StubAny networkName(int) { static StubAny s; return s; }
};

#endif // __HS_STUB_QSYSTEMNETWORKINFO_H__
