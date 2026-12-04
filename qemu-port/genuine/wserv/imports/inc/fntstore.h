// fntstore.h -- SUBSTITUTE for the SDK FNTSTR font-store header.
//
// FNTSTR is not in this tree: oss.FCL.sf.os.graphics ships the font *clients*
// (fbs/fontandbitmapserver/sfbs, graphicsdeviceinterface/bitgdi/sbit) which
// include <fntstore.h>, but the component that defines it (and the classes
// below) is the closed FNTSTR library.  gdi.h/fbs.h/bitstd.h therefore do not
// compile against the tree as-is.
//
// This header declares the FNTSTR types those sources name.  The class
// *shapes* here are the port's own (member order included): nothing in this
// build receives a TOpenFontMetrics/CBitmapFont/... from outside, because the
// real FNTSTR is absent, so the layout stays consistent between the DLLs this
// directory builds.  Implementations of CBitmapFont/CLinkedTypefaceSpecification
// bodies are in genuine/gdi/imports/fntstore_stub.cpp.
#ifndef __FNTSTORE_H_STUB__
#define __FNTSTORE_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <gdi.h>
#include <openfont.h>

/** Algorithmic style flags applied on top of a bitmap font (FNTSTR). */
class TAlgStyle
	{
public:
	TAlgStyle();
	TAlgStyle(const TAlgStyle& aStyle);
	TAlgStyle& operator=(const TAlgStyle& aStyle);
	TBool operator==(const TAlgStyle& aStyle) const;
	TBool operator!=(const TAlgStyle& aStyle) const;

	TBool IsBold() const { return iFlags&EBold; }
	TBool IsItalic() const { return iFlags&EItalic; }
	TBool IsMono() const { return iFlags&EMono; }
	TBool IsSuper() const { return iFlags&ESuper; }
	TBool IsSub() const { return iFlags&ESub; }
	void SetIsBold(TBool aValue);
	void SetIsItalic(TBool aValue);
	void SetIsMono(TBool aValue);
	void SetIsSuper(TBool aValue);
	void SetIsSub(TBool aValue);
	TInt WidthFactor() const { return iWidthFactor; }
	TInt HeightFactor() const { return iHeightFactor; }
	void SetWidthFactor(TInt aFactor) { iWidthFactor=aFactor; }
	void SetHeightFactor(TInt aFactor) { iHeightFactor=aFactor; }
private:
	enum { EBold=0x01, EItalic=0x02, EMono=0x04, ESuper=0x08, ESub=0x10 };
	TInt iFlags;
	TInt iWidthFactor;
	TInt iHeightFactor;
public:
	/** Baseline shift applied to the glyphs, in pixels. */
	TInt iBaselineOffsetInPixels;
	TInt iReserved;
	};

/** Whole-font metrics of an open font face. */
class TOpenFontMetrics
	{
public:
	TInt MaxHeight() const { return iMaxHeight; }
	TInt MaxDepth() const { return iMaxDepth; }
	TInt MaxWidth() const { return iMaxWidth; }
	TInt Height() const { return iMaxHeight+iMaxDepth; }
	TInt Ascent() const { return iMaxHeight; }
	TInt BaselineCorrection() const { return iBaselineCorrection; }
	void SetMaxHeight(TInt aValue) { iMaxHeight=aValue; }
	void SetMaxDepth(TInt aValue) { iMaxDepth=aValue; }
	void SetMaxWidth(TInt aValue) { iMaxWidth=aValue; }
private:
	TInt iMaxHeight;
	TInt iMaxDepth;
	TInt iMaxWidth;
	TInt iBaselineCorrection;
	};

/** Per-character metrics returned by the font store. */
class TCharacterMetrics
	{
public:
	TInt Width() const { return iWidth; }
	TInt Height() const { return iHeight; }
	TInt HorizAdvance() const { return iHorizAdvance; }
	TInt VertAdvance() const { return iVertAdvance; }
	TInt HorizBearingX() const { return iHorizBearingX; }
	TInt HorizBearingY() const { return iHorizBearingY; }
	TInt VertBearingX() const { return iVertBearingX; }
	TInt VertBearingY() const { return iVertBearingY; }
	void SetWidth(TInt aValue) { iWidth=aValue; }
	void SetHeight(TInt aValue) { iHeight=aValue; }
	void SetHorizAdvance(TInt aValue) { iHorizAdvance=aValue; }
	void SetVertAdvance(TInt aValue) { iVertAdvance=aValue; }
	void SetHorizBearingX(TInt aValue) { iHorizBearingX=aValue; }
	void SetHorizBearingY(TInt aValue) { iHorizBearingY=aValue; }
	void SetVertBearingX(TInt aValue) { iVertBearingX=aValue; }
	void SetVertBearingY(TInt aValue) { iVertBearingY=aValue; }
private:
	TInt iWidth;
	TInt iHeight;
	TInt iHorizAdvance;
	TInt iVertAdvance;
	TInt iHorizBearingX;
	TInt iHorizBearingY;
	TInt iVertBearingX;
	TInt iVertBearingY;
	};

/** Face-level attributes of an open font. */
class TOpenFontFaceAttrib
	{
public:
	TOpenFontFaceAttrib();
	TInt CopyrightStart() const { return iCopyrightStart; }
	TInt CopyrightEnd() const { return iCopyrightEnd; }
	TInt DesignerStart() const { return iDesignerStart; }
	TInt DesignerEnd() const { return iDesignerEnd; }
	TInt ManufacturerStart() const { return iManufacturerStart; }
	TInt ManufacturerEnd() const { return iManufacturerEnd; }
	TInt VendorStart() const { return iVendorStart; }
	TInt VendorEnd() const { return iVendorEnd; }
	TInt VersionStart() const { return iVersionStart; }
	TInt VersionEnd() const { return iVersionEnd; }
	TInt SymbolStart() const { return iSymbolStart; }
	TInt SymbolEnd() const { return iSymbolEnd; }
	void SetCopyright(TInt aStart,TInt anEnd) { iCopyrightStart=aStart; iCopyrightEnd=anEnd; }
	void SetDesigner(TInt aStart,TInt anEnd) { iDesignerStart=aStart; iDesignerEnd=anEnd; }
	void SetManufacturer(TInt aStart,TInt anEnd) { iManufacturerStart=aStart; iManufacturerEnd=anEnd; }
	void SetVendor(TInt aStart,TInt anEnd) { iVendorStart=aStart; iVendorEnd=anEnd; }
	void SetVersion(TInt aStart,TInt anEnd) { iVersionStart=aStart; iVersionEnd=anEnd; }
	void SetSymbol(TInt aStart,TInt anEnd) { iSymbolStart=aStart; iSymbolEnd=anEnd; }
private:
	TInt iCopyrightStart, iCopyrightEnd;
	TInt iDesignerStart, iDesignerEnd;
	TInt iManufacturerStart, iManufacturerEnd;
	TInt iVendorStart, iVendorEnd;
	TInt iVersionStart, iVersionEnd;
	TInt iSymbolStart, iSymbolEnd;
	};

class CBitmapFont;
class CFbsTypefaceStore;

// The shaping parameter classes are genuine GDI types (ShapeImpl.h); the SDK
// fntstore.h pulls them in, and so does this one.
#include <graphics/shapeimpl.h>

/** Shaping parameters as sent to the server (FNTSTR). */
class TShapeMessageParameters
	{
public:
	TInt iStart;
	TInt iEnd;
	TInt iScript;
	TInt iLanguage;
	};

/** A linked-typeface (font family) specification. */
class CLinkedTypefaceGroup;
class CLinkedTypefaceElementSpec;
class CLinkedTypefaceSpecification;

// Linked-typeface IPC payload.  The array bounds are this port's own (the SDK
// constants are not in the tree); they size the shared buffers only.
const TInt KMaxLinkedTypefaceGroups=16;
const TInt KMaxLinkedTypefaces=64;

class TLinkedTypefaceGroupArgs
	{
public:
	TInt iGroupId;
	TInt iBaselineShift;
	TInt iScalingOption;
	TInt iBoldnessPercentage;
	TInt iItalicAngle;
	};

class TLinkedTypefaceElementArgs
	{
public:
	TBuf<KMaxTypefaceNameLength> iName;
	TInt iGroupId;
	TBool iIsCanonical;
	};

class TLinkedTypefaceSpecificationArgs
	{
public:
	TLinkedTypefaceSpecificationArgs();
	TLinkedTypefaceSpecificationArgs& operator=(const CLinkedTypefaceSpecification& aSpec);
public:
	TInt iGroupSize;
	TLinkedTypefaceGroupArgs iGroups[KMaxLinkedTypefaceGroups];
	TInt iSize;
	TLinkedTypefaceElementArgs iTypefaces[KMaxLinkedTypefaces];
	};

/** One group of a linked typeface. */
class CLinkedTypefaceGroup : public CBase
	{
public:
	IMPORT_C ~CLinkedTypefaceGroup();
	IMPORT_C static CLinkedTypefaceGroup* NewLC(TInt aGroupId);
	IMPORT_C static CLinkedTypefaceGroup* NewL(TInt aGroupId);
	IMPORT_C void SetBaselineShift(TInt aValue);
	IMPORT_C void SetScalingOption(TInt aOption);
	IMPORT_C void SetBoldnessPercentage(TInt aPercentage);
	IMPORT_C void SetItalicAngle(TInt anAngle);
public:
	TLinkedTypefaceGroupArgs iArgs;
	};

/** One typeface inside a linked typeface. */
class CLinkedTypefaceElementSpec : public CBase
	{
public:
	IMPORT_C ~CLinkedTypefaceElementSpec();
	IMPORT_C static CLinkedTypefaceElementSpec* NewLC(const TDesC& aName,TInt aGroupId);
	IMPORT_C static CLinkedTypefaceElementSpec* NewL(const TDesC& aName,TInt aGroupId);
	IMPORT_C void SetCanonical(TBool aValue);
public:
	TLinkedTypefaceElementArgs iArgs;
	};

class CLinkedTypefaceSpecification : public CBase
	{
public:
	IMPORT_C ~CLinkedTypefaceSpecification();
	IMPORT_C static CLinkedTypefaceSpecification* NewL();
	IMPORT_C static CLinkedTypefaceSpecification* NewLC();
	IMPORT_C TInt TypefaceCount() const;
	IMPORT_C void AddLinkedTypefaceGroupL(const CLinkedTypefaceGroup& aGroup);
	IMPORT_C void AddTypefaceAtBackL(const CLinkedTypefaceElementSpec& aTypeface);
	IMPORT_C const TDesC& Name() const;
	IMPORT_C void SetNameL(const TDesC& aName);
	IMPORT_C void Clear();
public:
	TLinkedTypefaceSpecificationArgs iArgs;
	};

/** A font instance held by the font store: CFont plus algorithmic style. */
class CBitmapFont : public CFont
	{
public:
	// CFont keeps these private; FNTSTR's derived font re-exposes the ones
	// bitgdi/fbscli call as `font->CBitmapFont::DoXxx()`.  The CFont pure
	// virtuals are answered here so the class is complete for this build.
	TInt DoHeightInPixels() const { return iHeightInPixels; }
	TInt DoAscentInPixels() const { return iHeightInPixels>0 ? iHeightInPixels-1 : 0; }
	TInt DoDescentInPixels() const { return iHeightInPixels>0 ? 1 : 0; }
	TUid DoTypeUid() const { return iUid; }
	TInt DoCharWidthInPixels(TChar) const { return iByteWidth; }
	TInt DoTextWidthInPixels(const TDesC& aText) const { return aText.Length()*iByteWidth; }
	TInt DoBaselineOffsetInPixels() const { return iAlgStyle.iBaselineOffsetInPixels; }
	TInt DoTextCount(const TDesC& aText,TInt) const { return aText.Length(); }
	TInt DoTextCount(const TDesC& aText,TInt,TInt& aExcess) const
		{ aExcess=0; return aText.Length(); }
	TInt DoMaxCharWidthInPixels() const { return iByteWidth; }
	TInt DoMaxNormalCharWidthInPixels() const { return iByteWidth; }
	TFontSpec DoFontSpecInTwips() const { return iFontSpec; }
	TInt DoExtendedFunction(TUid aFunctionId,TAny* aParam = NULL) const;

	TBool IsOpenFont() const { return iIsOpenFont; }
	TBool GetFontMetrics(TOpenFontMetrics& aMetrics) const;
	TCharacterMetrics CharacterMetrics(TInt aCode,const TUint8*& aBytes) const;
	TBool GetCharacterData(TInt aServerHandle,TUint aCode,TOpenFontCharMetrics& aMetrics,
		const TUint8*& aBitmap) const;
	TGlyphBitmapType GlyphBitmapType() const { return iGlyphBitmapType; }
	void SetGlyphBitmapType(TGlyphBitmapType aType) { iGlyphBitmapType=aType; }
public:
	TAlgStyle iAlgStyle;
	TInt iHandle;
	TInt iServerHandle;
	TInt iAddressOffset;
	TInt iDataOffset;
	TIpcArgs* iSettings;
	TUid iUid;
	TInt iHeightInPixels;
	TInt iByteWidth;
	TBool iIsOpenFont;
	TFontSpec iFontSpec;
	TGlyphBitmapType iGlyphBitmapType;
	};

#endif
