// in_sock.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  The sockets
// framework is not in this workspace's package set; AvKon's only use is the
// TInetAddr value type in CAknIpFieldSettingPage / CAknQueryControl.
#ifndef __AK_IN_SOCK_SUBSTITUTE_H__
#define __AK_IN_SOCK_SUBSTITUTE_H__

#include <e32std.h>

// The EIKCTL IP-address editor builds/dissects IPv4 addresses byte by byte.
#define INET_ADDR(a,b,c,d) ((TUint32)(((TUint)(a)<<24)|((TUint)(b)<<16)| \
                                      ((TUint)(c)<<8)|(TUint)(d)))
const TUint32 KInetAddrNetMaskA = 0xFF000000;
const TUint32 KInetAddrNetMaskB = 0x00FF0000;
const TUint32 KInetAddrNetMaskC = 0x0000FF00;
const TInt KInetAddrShiftA = 24;
const TInt KInetAddrShiftB = 16;
const TInt KInetAddrShiftC = 8;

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
