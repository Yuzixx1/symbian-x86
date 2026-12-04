// caf_stub.cpp -- CAF (Content Access Framework) client bodies for the
// genuine APPARC/APFILE/APGRFX build.  PORT GLUE, not Symbian source.
//
// CAF is not in the workspace (no source, no headers, no .def), so the subset
// apfile/apfmimecontentpolicy.cpp uses is declared in imports/inc/caf/content.h
// and given bodies here.  Every GetAttribute reports KErrNotSupported, which
// apfmimecontentpolicy treats the same as "not protected": the closed-content
// checks stay inactive and no file is wrongly refused.  Fabricating an
// EIsProtected=1 answer would invent DRM state no CAF server ever reported.

#include <e32base.h>
#include <f32file.h>
#include <caf/content.h>

namespace ContentAccess {

CContent* CContent::NewL(RFile&)
	{
	// No CAF server: no content object can be created.  The policy layer
	// TRAP-wraps this path and treats the leave as "not closed content".
	User::Leave(KErrNotFound);
	return 0;
	}

CContent* CContent::NewL(const TDesC&, TContentShareMode)
	{
	User::Leave(KErrNotFound);
	return 0;
	}

CContent* CContent::NewLC(RFile&)
	{
	User::Leave(KErrNotFound);
	return 0;
	}

CContent* CContent::NewLC(const TDesC&, TContentShareMode)
	{
	User::Leave(KErrNotFound);
	return 0;
	}

CContent::~CContent() {}

TInt CContent::GetAttribute(TInt, TInt& aValue)
	{
	aValue = 0;
	return KErrNotSupported;
	}

} // namespace ContentAccess
