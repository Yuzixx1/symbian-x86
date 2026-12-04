/* HbMessageBox -- GENERATED fail-closed substitute for the absent Qt/Hb/Mobility/XQ runtime. */
#ifndef __HS_STUB_HBMESSAGEBOX_H__
#define __HS_STUB_HBMESSAGEBOX_H__
#include <stub_any.h>
#include <qstring.h>

class HbMessageBox : virtual public StubAny {
public:
    HbMessageBox() {}
    template<class T> HbMessageBox(const T&) {}
    template<class T1, class T2> HbMessageBox(const T1&, const T2&) {}
    template<class T1, class T2, class T3> HbMessageBox(const T1&, const T2&, const T3&) {}
    virtual ~HbMessageBox() {}
    enum StandardButton { Yes = 1, No = 2, Cancel = 4, Ok = 8, Discard = 16, Save = 32 };
    enum { YesRole = 1, CancelRole = 2 };
    enum MessageBoxType { MessageTypeQuestion = 1, MessageTypeInformation = 2, MessageTypeWarning = 3, MessageTypeError = 4, MessageTypeNone = 0 };
};

#endif // __HS_STUB_HBMESSAGEBOX_H__
