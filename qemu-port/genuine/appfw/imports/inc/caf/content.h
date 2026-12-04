// caf/content.h -- substitute for the CAF (Content Access Framework)
// client header.  PORT GLUE, not upstream source.
//
// CAF is not in this workspace: no caf/lib, no caf component source.  The only
// consumer in the appfw images is apfile/apfmimecontentpolicy.cpp, whose closed-
// content check asks a CContent handle for two attributes.  This declares just
// that subset; the bodies are in imports/caf_stub.cpp and report KErrNotSupported
// for every attribute, which apfmimecontentpolicy treats exactly like
// "content is not protected" -- the honest answer with no CAF server present.
//
// The attribute identifiers are names only here (the stub never compares them);
// no Symbian caf header exists in the workspace to copy values from.
#ifndef __APPFW_SUBSTITUTE_CAF_CONTENT_H__
#define __APPFW_SUBSTITUTE_CAF_CONTENT_H__

#include <e32base.h>
#include <f32file.h>

namespace ContentAccess {

enum TAttribute
	{
	EIsProtected = 0x00001000,
	EIsForwardable = 0x00001001,
	};

enum TContentShareMode
	{
	EContentShareReadOnly,
	EContentShareReadWrite
	};

class CContent : public CBase
	{
public:
	IMPORT_C static CContent* NewL(RFile& aFile);
	IMPORT_C static CContent* NewL(const TDesC& aURI,
			TContentShareMode aShareMode = EContentShareReadWrite);
	IMPORT_C static CContent* NewLC(RFile& aFile);
	IMPORT_C static CContent* NewLC(const TDesC& aURI,
			TContentShareMode aShareMode = EContentShareReadWrite);
	IMPORT_C ~CContent();
	IMPORT_C TInt GetAttribute(TInt aAttribute, TInt& aValue);
	};

} // namespace ContentAccess

#endif // __APPFW_SUBSTITUTE_CAF_CONTENT_H__
