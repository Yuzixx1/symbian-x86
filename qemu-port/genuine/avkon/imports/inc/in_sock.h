// in_sock.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  The sockets
// framework is not in this workspace's package set; AvKon's only use is the
// TInetAddr value type in CAknIpFieldSettingPage / CAknQueryControl.
#ifndef __AK_IN_SOCK_SUBSTITUTE_H__
#define __AK_IN_SOCK_SUBSTITUTE_H__

#include <e32std.h>

class TInetAddr
    {
public:
    IMPORT_C TInetAddr();
    IMPORT_C TInetAddr(TUint32 aAddress, TUint aPort = 0);
    IMPORT_C TBool IsUnspecified() const;
    IMPORT_C TUint32 Address() const;
    IMPORT_C void SetAddress(TUint32 aAddress);
    IMPORT_C TUint Port() const;
    IMPORT_C void SetPort(TUint aPort);
    IMPORT_C TInt Input(const TDesC& aDes);
    IMPORT_C void Output(TDes& aDes) const;
    };

// Minimal RSocket/RHostResolver surface for the one AvKon use site.
class RHostResolver;

#endif // __AK_IN_SOCK_SUBSTITUTE_H__
