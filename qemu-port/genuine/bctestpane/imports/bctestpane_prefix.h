// bctestpane_prefix.h -- PORT GLUE, not upstream source.
//
// Force-included (-include) into every BCTestPane translation unit, the same
// role genuine/avkon/imports/avkon_prefix.h plays for the AvKon chunk: the
// genuine S60 5th edition sources were written against a finished
// epoc32/include and assume the base declarations (and the absent-library
// substitutes the UIKON/AvKon chunks own) are already visible.  Nothing here
// shadows a real tree header.
#ifndef __BCT_BCTESTPANE_PREFIX_H__
#define __BCT_BCTESTPANE_PREFIX_H__

#include <e32std.h>
#include <e32base.h>
#include <e32debug.h>

// The UIKON/AvKon chunk prefixes: genuine component headers pulled in ahead of
// the AvKon app headers, plus the substitute declarations for libraries that
// are not genuine images in this tree (see genuine/avkon/README.md).
#include <avkon_prefix.h>

#endif // __BCT_BCTESTPANE_PREFIX_H__
