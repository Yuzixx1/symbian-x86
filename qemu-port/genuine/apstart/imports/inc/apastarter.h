/* apastarter.h -- PORT GLUE substitute header, not upstream source.
 *
 * The genuine apstart sources (apstart/apstart.h) include <apastarter.h>, the
 * SDK-era header that declares the CApaStarter abstract base.  That header is
 * not in the upstream tree (only its consumers are: apstart/apstart.cpp and
 * applaunchservices/applaunchplugins/apstartsrc), so this substitute declares
 * the base class exactly as apstart.h overrides it:
 *
 *   class CApaStarter : public CBase
 *       WaitForApparcToInitialiseL() = 0
 *       StartAppL(const TDesC&, const TDesC&, TBool, TBool, TThreadId&) = 0
 *       StartAppL(const TDesC&, const TDesC&, TBool, TBool, TThreadId&,
 *                 TRequestStatus&) = 0
 *       InitApparcServer(TRequestStatus&) = 0
 *       InitApparcServerCancel() = 0
 *
 * The destructor comes from CBase (virtual, inline-empty), which matches the
 * genuine binary's shape: eabi/apstartu.def exports only CApaAppStart::NewL,
 * so no CApaStarter symbol is imported or exported by the genuine image.
 */
#ifndef __APSTART_APASTARTER_H__
#define __APSTART_APASTARTER_H__

#include <e32base.h>

class CApaStarter : public CBase
	{
public:
	virtual void WaitForApparcToInitialiseL() = 0;
	virtual void InitApparcServer(TRequestStatus& aStatus) = 0;
	virtual void InitApparcServerCancel() = 0;
	virtual void StartAppL(const TDesC& aFileName, const TDesC& aArgs,
		TBool aViewLess, TBool aStartInBackground, TThreadId& aThreadId) = 0;
	virtual void StartAppL(const TDesC& aFileName, const TDesC& aArgs,
		TBool aViewLess, TBool aStartInBackground, TThreadId& aThreadId,
		TRequestStatus& aRequestStatusForRendezvous) = 0;
	};

#endif // __APSTART_APASTARTER_H__
