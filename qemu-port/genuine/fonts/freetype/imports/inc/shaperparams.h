// shaperparams.h -- SUBSTITUTE for the SDK font-shaping parameter header.
//
// The shaping parameter types the genuine sources name live in the genuine gdi
// ShapeImpl.h, and the shaper-factory class FBSTOP.CPP installs into the font
// store is declared by the substitute fntstore.h (which this header pulls in
// exactly as the SDK header does).  FNTSTR, which really defines CShaperFactory,
// is absent from the tree, so its NewL refuses.
#ifndef __SHAPERPARAMS_H_STUB__
#define __SHAPERPARAMS_H_STUB__
#include <fntstore.h>
#endif
