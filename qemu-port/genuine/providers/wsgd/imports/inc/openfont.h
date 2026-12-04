// openfont.h -- SUBSTITUTE for the SDK open-font header (fntstr / FNTSTR lib).
//
// Absent from this tree: kernelhwsrv/ ships no FNTSTR, and
// oss.FCL.sf.os.graphics ships the *client* components only, which include
// <openfont.h> but never define it.  The definitions below are the subset the
// genuine gdi/bitgdi/fbscli sources actually use, declared inline so the image
// is self-consistent without the real open-font engine.
//
// Layout note: every consumer of TOpenFontCharMetrics in this build (gdi.dll,
// bitgdi.dll, fbscli.dll) is compiled against THIS header, so the member
// layout stays consistent inside the port even though it is a stub.
#ifndef __OPENFONT_H_STUB__
#define __OPENFONT_H_STUB__

#include <e32std.h>
#include <gdi.h>

class TCharacterMetrics;

/** Per-glyph metrics of an open (glyph-outline) font. */
class TOpenFontCharMetrics
	{
public:
	TInt Width() const { return iWidth; }
	TInt Height() const { return iHeight; }
	TInt HorizBearingX() const { return iHorizBearingX; }
	TInt HorizBearingY() const { return iHorizBearingY; }
	TInt VertBearingX() const { return iVertBearingX; }
	TInt VertBearingY() const { return iVertBearingY; }
	TInt HorizAdvance() const { return iHorizAdvance; }
	TInt VertAdvance() const { return iVertAdvance; }

	void SetWidth(TInt aWidth) { iWidth=aWidth; }
	void SetHeight(TInt aHeight) { iHeight=aHeight; }
	void SetHorizBearingX(TInt aValue) { iHorizBearingX=aValue; }
	void SetHorizBearingY(TInt aValue) { iHorizBearingY=aValue; }
	void SetVertBearingX(TInt aValue) { iVertBearingX=aValue; }
	void SetVertBearingY(TInt aValue) { iVertBearingY=aValue; }
	void SetHorizAdvance(TInt aValue) { iHorizAdvance=aValue; }
	void SetVertAdvance(TInt aValue) { iVertAdvance=aValue; }

	void GetHorizBounds(TRect& aRect) const
		{ aRect=TRect(TPoint(iHorizBearingX,iHorizBearingY),TSize(iWidth,iHeight)); }
	void GetVertBounds(TRect& aRect) const
		{ aRect=TRect(TPoint(iVertBearingX,iVertBearingY),TSize(iWidth,iHeight)); }

	TGlyphBitmapType GlyphType() const { return iGlyphType; }
	void SetGlyphType(TGlyphBitmapType aType) { iGlyphType=aType; }

	/** Converts to the font store's TCharacterMetrics (fntstore.h). */
	void GetTCharacterMetrics(TCharacterMetrics& aMetrics) const;
private:
	TGlyphBitmapType iGlyphType;
	TInt iWidth;
	TInt iHeight;
	TInt iHorizBearingX;
	TInt iHorizBearingY;
	TInt iVertBearingX;
	TInt iVertBearingY;
	TInt iHorizAdvance;
	TInt iVertAdvance;
	};

#endif
