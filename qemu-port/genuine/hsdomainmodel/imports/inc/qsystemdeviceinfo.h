/* QSystemDeviceInfo -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_QSYSTEMDEVICEINFO_H__
#define __HS_STUB_QSYSTEMDEVICEINFO_H__
#include <stub_any.h>
#include <qstring.h>

class QSystemDeviceInfo : virtual public StubAny {
public:
    QSystemDeviceInfo() {}
    template<class T> QSystemDeviceInfo(const T&) {}
    template<class T1, class T2> QSystemDeviceInfo(const T1&, const T2&) {}
    template<class T1, class T2, class T3> QSystemDeviceInfo(const T1&, const T2&, const T3&) {}
    virtual ~QSystemDeviceInfo() {}
    enum Profile { UnknownProfile = 0, SilentProfile, NormalProfile, LoudProfile, VibrateProfile, OfflineProfile };
    enum SimStatus { SimNotAvailable = 0, SimAvailable, SimReady, SingleSimAvailable };
};

#endif // __HS_STUB_QSYSTEMDEVICEINFO_H__
