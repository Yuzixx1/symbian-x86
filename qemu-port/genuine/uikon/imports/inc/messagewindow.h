// messagewindow.h -- PORT GLUE, not upstream source.
//
// WSERV's message windows (the "info/busy" floating window).  The class lives in
// the window-server client headers, which this tree does not carry for the
// message-window half, and CEikMsgWin (genuine UIKON) owns one.  Declarations
// only: every method is a link stub, so no message window is displayed.
#ifndef __MESSAGEWINDOW_H_STUB__
#define __MESSAGEWINDOW_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <w32std.h>

class RClock;

class RMessageWindow
	{
public:
	enum { EMaxTextLength = 256 };

	RMessageWindow();
	RMessageWindow(RClock& aClock, RBlankWindow& aBlankWindow);
	RMessageWindow(RAnimDll& aAnimDll, RBlankWindow& aBlankWindow);

	void ConstructL(RClock& aClock, TInt aPriority, RWindow& aBlankWindow);
	void Destroy();
	void GetBorders(TMargins& aMargins);
	void SetBorders(const TMargins& aMargins);
	void StartDisplay(TBool aWait, TInt aDelay, const TDesC& aText);
	void StartDisplay(TBool aWait, TInt aDelay,
	                  const TTimeIntervalMicroSeconds32& aDuration,
	                  const TDesC& aText);
	void StartDisplay(TBool aWait, const TTimeIntervalMicroSeconds32& aDelay,
	                  const TDesC& aText);
	void CancelDisplay();
	void SetTextL(const TDesC& aText);
	void SetCorner(TInt aCorner);

private:
	TInt iReserved[16];
	};

#endif // __MESSAGEWINDOW_H_STUB__
