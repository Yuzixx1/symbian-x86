// in_sock.h -- PORT GLUE, not upstream source.
//
// The sockets framework (ESOCK) is absent from this workspace's package set.
// The genuine notifsrc sources only need TInetAddr as a value type in
// aknquerydata.h's TAknQueryData<TInetAddr> specialisation; the declarations
// below mirror the genuine shape and carry no implementation.  Import stubs
// are confined to this chunk's imports/inc/ and are reported by
// tools/r1_genuine_aknnotify_test.py.
#ifndef __AKNNOTIFY_IN_SOCK_SUBSTITUTE_H__
#define __AKNNOTIFY_IN_SOCK_SUBSTITUTE_H__

#include <e32std.h>

class TInetAddr
    {
public:
    TInetAddr() {}
    TInetAddr(TUint32 aAddress, TUint aPort = 0) : iAddress(aAddress), iPort(aPort) {}
    TBool IsUnspecified() const { return iAddress == 0; }
    TUint32 Address() const { return iAddress; }
    void SetAddress(TUint32 aAddress) { iAddress = aAddress; }
    TUint Port() const { return iPort; }
    void SetPort(TUint aPort) { iPort = aPort; }
    TInt Input(const TDesC&);
    void Output(TDes&) const;
private:
    TUint32 iAddress;
    TUint iPort;
    };

#endif  // __AKNNOTIFY_IN_SOCK_SUBSTITUTE_H__
