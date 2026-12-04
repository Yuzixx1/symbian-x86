// apaidpartner.h -- PORT GLUE, not upstream source.
//
// APPARC embedded-document partner interface.
#ifndef __APAIDPARTNER_H_STUB__
#define __APAIDPARTNER_H_STUB__

#include <e32std.h>
#include <apaid.h>

/** Notified when an embedded document should be saved or closed (APPARC). */
class MApaEmbeddedDocObserver
	{
public:
	enum TMode
		{
		EStayInEdit = 0,
		EExitEdit,
		};

	virtual void NotifyExit(TMode aMode) = 0;
	};

/** Filter used when listing embeddable applications (APPARC). */
class TApaEmbeddabilityFilter
	{
public:
	enum TEmbeddability
		{
		EEmbeddableOnly = 0x01,
		EEmbeddable = 0x02,
		};

	TApaEmbeddabilityFilter();
	void AddEmbeddability(TInt aEmbeddability);
	TInt Count() const;
	TEmbeddability operator[](TInt aIndex) const;

private:
	TUint32 iMask;
	};

#endif // __APAIDPARTNER_H_STUB__
