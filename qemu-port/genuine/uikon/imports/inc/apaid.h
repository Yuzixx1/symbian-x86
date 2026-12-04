// apaid.h -- PORT GLUE, not upstream source.
//
// APPARC identifiers: an application identifier is a uid plus a file name.
#ifndef __APAID_H_STUB__
#define __APAID_H_STUB__

#include <e32std.h>
#include <f32file.h>

/** Identifies an application instance (APPARC). */
class TApaAppIdentifier
	{
public:
	TApaAppIdentifier();
	TApaAppIdentifier(TUid aAppUid, const TDesC& aFullName);

public:
	TUid iAppUid;
	TFileName iFullName;
	};

/** Identifies an embedded document's owner (APPARC). */
class TApaEmbeddableDocument
	{
public:
	TApaEmbeddableDocument();

public:
	TUid iAppUid;
	TInt iReserved[4];
	};

#endif // __APAID_H_STUB__
