// apgtask.h -- PORT GLUE, not upstream source.
//
// APPARC task list: the task list UI and EIKON's application switching use it.
// Declarations only; bodies are link stubs (no tasks are ever listed).
#ifndef __APGTASK_H_STUB__
#define __APGTASK_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <w32std.h>
#include <apaid.h>

/** One running application task (APPARC). */
class TApaTask
	{
public:
	TApaTask();
	TApaTask(RWsSession& aWsSession);

	void SetWgId(TInt aWgId);
	TInt WgId() const;
	TBool Exists() const;
	TUid AppUid() const;
	TUid DocUid() const;
	void SwitchOpenFileL(const TDesC& aFileName);
	void SendToBackground();
	void BringToForeground();
	void KillTask(TInt aReason);
	void EndTask();
	void SendSystemEvent(TUid aEvent);
	void SendSystemEvent(TInt aEvent);
	void SendMessage(TUid aMessageUid, const TDesC8& aMessageParameters) const;

private:
	TInt iWgId;
	RWsSession* iWsSession;
	};

/** List of running application tasks (APPARC). */
class TApaTaskList
	{
public:
	TApaTaskList(RWsSession& aWsSession);

	TApaTask FindApp(TUid aAppUid) const;
	TApaTask FindDoc(const TDesC& aDocName) const;
	TApaTask FindByPos(TInt aPos) const;
	TInt Count() const;

private:
	RWsSession& iWsSession;
	};

#endif // __APGTASK_H_STUB__
