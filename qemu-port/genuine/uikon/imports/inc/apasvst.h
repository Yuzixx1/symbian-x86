// apasvst.h -- PORT GLUE, not upstream source.
//
// APPARC application server state and the system-event plumbing EIKON uses to
// forward events (power, switch-off) to the running application.
#ifndef __APASVST_H_STUB__
#define __APASVST_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <apadef.h>

/** Startup parameters handed to a server application (APPARC). */
class TApaAppStartupParams
	{
public:
	TApaAppStartupParams();

public:
	TInt iReserved[8];
	};

/** Application-server command codes forwarded by EIKON (APPARC). */
enum TApaServerOpcode
	{
	EApaServerOpcodeStartApp = 0,
	EApaServerOpcodeSystemEvent,
	};

/** Result code returned by an app-server security check (APPARC/CPolicyServer). */
typedef CPolicyServer::TCustomResult TCustomResult;

/** Client-side base for an app-server service session (APPARC). */
class RApaAppServiceBase : public RSessionBase
	{
public:
	IMPORT_C RApaAppServiceBase();

	IMPORT_C void ConnectExistingByNameL(const TDesC& aServerName);
	IMPORT_C void ConnectExistingByNameL(const TDesC& aServerName,
	                                     const TSecurityPolicy& aSecurityPolicy);
	IMPORT_C void ConnectNewL(TUid aServerUid);
	IMPORT_C void Close();

protected:
	IMPORT_C void ConnectByNameL(const TDesC& aServerName);

private:
	TInt iReserved[4];
	};

/** Server-side base for one app-server service (APPARC). */
class CApaAppServiceBase : public CBase
	{
public:
	IMPORT_C CApaAppServiceBase();
	virtual ~CApaAppServiceBase();

	IMPORT_C void ConstructL(const TDesC& aServiceName);

protected:
	IMPORT_C CApaAppServiceBase(const TUid& aServiceUid);

private:
	TInt iReserved[4];
	};

/** Server-side base for a server application (APPARC). */
class CApaAppServer : public CBase
	{
public:
	virtual ~CApaAppServer();

	IMPORT_C virtual void ConstructL(const TDesC& aFixedServerName);
	IMPORT_C virtual CApaAppServiceBase* CreateServiceL(TUid aServiceType) const;
	IMPORT_C void NotifyServerExit(TInt aReason);
	IMPORT_C virtual TCustomResult CreateServiceSecurityCheckL(
			TUid aServiceType, const RMessage2& aMsg, TInt& aAction,
			TSecurityInfo& aMissing);

private:
	TInt iReserved[4];
	};

#endif // __APASVST_H_STUB__
