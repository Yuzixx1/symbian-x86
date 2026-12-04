// frmtlay.h -- PORT GLUE, ABI-extract of the genuine FORM header.
//
// The genuine FRMTLAY.H (textandloc textformatting/tbox) cannot be included
// here in full: it pulls the tagma/openfont/ecom chain, which this UIKON
// build's include tree does not carry.  But every UIKON/LAF consumer of it
// (lafmain.h's CLafEdwinCustomDrawBase / CLafEdwinCustomWrapBase) only needs
// the MFormCustomDraw/MFormCustomWrap mixins and their nested TParam /
// TLineInfo, so those declarations are copied VERBATIM from the genuine
// FRMTLAY.H -- same virtual sets, same order, same signatures, so the vtable
// layouts the port compiles against are bit-identical to the ones the genuine
// FORM.DLL and the AVKON/LAF Edwin custom-draw classes use.  (The previous
// shim invented a three-pure-virtual MFormCustomDraw with different
// signatures: a vtable-ABI landmine for every Edwin custom draw.)
//
// CParaFormat / TParaFormatMask / TCharFormat / CParaFormatLayer /
// CCharFormatLayer now come from the genuine txtfrmat.h / txtfmlyr.h symlinks
// in this directory; nothing here redeclares them.
#ifndef __FRMTLAY_H_PORT__
#define __FRMTLAY_H_PORT__

#include <e32std.h>
#include <e32base.h>
#include <gdi.h>
#include <txtfrmat.h>

/**
An abstract class which specifies the protocol for customising the way text
and its background are drawn.
@publishedAll
@released
*/
class MFormCustomDraw

	{
	public:
	
	class TParam
	/**
	Parameters used by several custom draw functions
	@publishedAll
	@released
	*/
		{
	public:
		TParam(CGraphicsContext& aGc,MGraphicsDeviceMap& aMap,const TPoint& aTextLayoutTopLeft,const TRect& aDrawRect):
			iGc(aGc), iMap(aMap), iTextLayoutTopLeft(aTextLayoutTopLeft), iDrawRect(aDrawRect) { }

		CGraphicsContext& iGc;
		MGraphicsDeviceMap& iMap;
		const TPoint& iTextLayoutTopLeft;
		const TRect& iDrawRect;
		};

	class TLineInfo
	/** 
	Contains the line metrics.
	@publishedAll
	@released
	*/
		{
	public:
		TLineInfo(const TRect& aOuterRect,const TRect& aInnerRect,TInt aBaseline):
			iOuterRect(aOuterRect), iInnerRect(aInnerRect), iBaseline(aBaseline) { }

		const TRect& iOuterRect;
		const TRect& iInnerRect;
		TInt iBaseline;
		};

	IMPORT_C virtual void DrawBackground(const TParam& aParam,const TRgb& aBackground,TRect& aDrawn) const;
	IMPORT_C virtual void DrawLineGraphics(const TParam& aParam,const TLineInfo& aLineInfo) const;
	IMPORT_C virtual void DrawText(const TParam& aParam,const TLineInfo& aLineInfo,const TCharFormat& aFormat,
						   const TDesC& aText,const TPoint& aTextOrigin,TInt aExtraPixels) const;
	IMPORT_C virtual TRgb SystemColor(TUint aColorIndex,TRgb aDefaultColor) const;

	IMPORT_C virtual void DrawText(const TParam& aParam,const TLineInfo& aLineInfo,const TCharFormat& aFormat,
						   const TDesC& aText,const TInt aStart, const TInt aEnd, const TPoint& aTextOrigin,TInt aExtraPixels) const;
	IMPORT_C virtual void MFormCustomDraw_Reserved_2();
	};


/** 
An interface class that can be derived from to implement custom line breaking.

@since 6.2

@see CTextLayout::SetCustomWrap()
@publishedAll
@released
*/
class MFormCustomWrap

	{
public:
	IMPORT_C virtual TUint LineBreakClass(TUint aCode,TUint& aRangeStart,TUint& aRangeEnd) const;
	IMPORT_C virtual TBool LineBreakPossible(TUint aPrevClass,TUint aNextClass,TBool aHaveSpaces) const;
	IMPORT_C virtual TBool GetLineBreakInContext(const TDesC& aText,TInt aMinBreakPos,TInt aMaxBreakPos,
												 TBool aForwards,TInt& aBreakPos) const;
	IMPORT_C virtual TBool IsHangingCharacter(TUint aChar) const;
private:
	IMPORT_C virtual void MFormCustomWrap_Reserved_1();
	IMPORT_C virtual void MFormCustomWrap_Reserved_2();	
	};

#endif // __FRMTLAY_H_PORT__
