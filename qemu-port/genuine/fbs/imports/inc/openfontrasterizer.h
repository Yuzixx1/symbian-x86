// openfontrasterizer.h -- SUBSTITUTE for the SDK open-font rasteriser header
// (part of the closed FNTSTR/open-font engine, absent from this tree).
//
// Only the class shape FBSERV's FBSTOP.CPP needs is declared.  The port has no
// outline rasteriser and no ECOM plugin registry, so COpenFontRasterizer::NewL
// refuses (see ../fntstore_stub.cpp) and the server keeps its inert font store.
#ifndef __OPENFONTRASTERIZER_H_STUB__
#define __OPENFONTRASTERIZER_H_STUB__
#include <e32std.h>
#include <e32base.h>

/** Outline (open font) rasteriser plugin interface. */
class COpenFontRasterizer : public CBase
	{
public:
	IMPORT_C static COpenFontRasterizer* NewL(TUid aInterfaceImplUid);
	virtual ~COpenFontRasterizer() {}
	};
#endif
