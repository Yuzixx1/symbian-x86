// apgcli.h -- PORT SUBSTITUTE (owned by genuine/caappscanner).
// Minimal APPARC launcher-client surface the caappscanner ECOM plugin uses.
// Shadows genuine/uikon/inc/apgcli.h (whose TApaCommand/
// TApaEmbeddabilityFilter references the casrv sources never satisfy).
#ifndef __CAAPPSCANNER_APGCLI_H__
#define __CAAPPSCANNER_APGCLI_H__

#include <e32std.h>
#include <e32base.h>
#include <f32file.h>

typedef TBuf<256> TApaAppCaption;

class TApaAppInfo
    {
public:
    TFileName iFullName;
    TUid iUid;
    TApaAppCaption iCaption;
    TApaAppCaption iShortCaption;
    };

struct TApaAppCapability
    {
    TBool iAppIsHidden;
    TBuf<256> iGroupName;
    };

typedef TPckgBuf<TApaAppCapability> TApaAppCapabilityBuf;

class TApaAppUpdateInfo
    {
public:
    enum TApaAppAction
        {
        EAppPresent = 0,
        EAppInfoChanged,
        EAppNotPresent
        };
    TUid iAppUid;
    TApaAppAction iAction;
    };

class RApaLsSession : public RSessionBase
    {
public:
    IMPORT_C RApaLsSession();
    IMPORT_C TInt Connect();
    IMPORT_C void Close();
    IMPORT_C void SetNotify(TBool yes, TRequestStatus& st);
  
    IMPORT_C void CancelNotify();
    IMPORT_C TInt GetAllApps(TInt aScreenNumber);
    IMPORT_C TInt GetNextApp(TApaAppInfo& aInfo);
    IMPORT_C TInt GetAppCapability(TApaAppCapabilityBuf& aBuf, TUid aAppUid);
    IMPORT_C TInt GetAppInfo(TApaAppInfo& aInfo, TUid aAppUid);
    IMPORT_C TInt GetAppType(TUid& aAppType, TUid aAppUid);
    IMPORT_C TInt GetDefaultScreenNumber(TInt& aScreenNumber) const;
  
    IMPORT_C TInt GetDefaultScreenNumber(TInt& aScreenNumber,
            const TUid& aAppUid) const;
    IMPORT_C TInt UpdatedAppsInfoL(RArray<TApaAppUpdateInfo>& aInfo);
  
    };

#endif
