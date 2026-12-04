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
class TOpenFontFaceAttribBase
	{
public:
	/** Length of the name block a face attribute carries (SDK value). */
	enum { ENameLength = 32 };
	};

class TOpenFontFaceAttrib : public TOpenFontFaceAttribBase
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
class TOpenFontGlyphData;      // defined with the server-side surface below
class COpenFontRasterizer;     // <openfontrasterizer.h>
class CShaperFactory;          // <shaperparams.h>
class CFontStore;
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

/** A shaped text run comes from the genuine gdi ShapeImpl.h (TShapeHeader). */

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
	TBuf<KMaxTypefaceNameLength> iName;   // set by SERVER.CPP before GetLinkedTypefaceL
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

	/** Rasterises one glyph into aOfgd (FNTSTR).  Inert here: no rasteriser. */
	TBool Rasterize(TInt aServerHandle,TUint aCode,TOpenFontGlyphData* aOfgd) const;
	/** FNTSTR members FBSERV's session handlers call; all inert (see below). */
	TBool GetFaceAttrib(TOpenFontFaceAttrib& aAttrib) const;
	TInt HasCharacterL(TUint aCode) const;
	TInt GetFontTable(TUint32 aTag,TAny*& aTable,TInt& aLength,TInt aServerHandle) const;
	void ReleaseFontTable(TUint32 aTag,TInt aServerHandle);
	TShapeHeader* ShapeTextL(const TDesC& aText,TInt aServerHandle,
		const TShapeMessageParameters& aParams);
	void DeleteShape(TInt aServerHandle,TAny* aShape);
	void GetGlyphOutline(TUint aCode,TBool aHinted,TAny*& aOutline,TInt& aLength,
		TInt aServerHandle) const;
	void ReleaseGlyphOutlines(TInt aCount,const TUint* aCodes,TBool aHinted,
		TInt aServerHandle) const;
	};

// --- server-side FNTSTR surface (FBSERV) -----------------------------------
// fbs/fontandbitmapserver/sfbs (the GENUINE server) calls into FNTSTR, the font
// store library, which is not present in this tree at all -- the audit's
// blocker C.  The declarations below are the subset the server's
// FBSCLI/FBSTOP/SERVER sources use, and their bodies are link-only stubs in
// ../fntstore_stub.cpp.  They keep the server genuinely sourced and bootable;
// they provide no fonts and no glyph rasterisation, which is why text drawing
// still needs the real FNTSTR (reported as a blocker in ../README.md).

/** One rasterised glyph: metrics plus a pointer to its bitmap. */
class TOpenFontGlyphData
	{
public:
	IMPORT_C static TOpenFontGlyphData* New(RHeap* aHeap,TInt aSize);
	TOpenFontCharMetrics* Metrics()
		{ return &iMetrics; }
	const TOpenFontCharMetrics* Metrics() const
		{ return &iMetrics; }
	TUint8* BitmapPointer()
		{ return reinterpret_cast<TUint8*>(this)+iBitmapOffset; }
	const TUint8* BitmapPointer() const
		{ return reinterpret_cast<const TUint8*>(this)+iBitmapOffset; }
	TInt MaxSize() const { return iSize; }
private:
	// Metrics first, then the glyph bitmap: the two offsets FBSCLI.CPP
	// (PointerToOffset(iOpenFontGlyphData->Metrics()/BitmapPointer())) hands to
	// clients are computed from these addresses, so the layout must be stable.
	TOpenFontCharMetrics iMetrics;
	TInt iBitmapOffset;
	TInt iSize;
	};

/** Text-shaper plugin interface (FNTSTR).  NewL refuses: no ECOM registry. */
class CShaperFactory : public CBase
	{
public:
	IMPORT_C static CShaperFactory* NewL(TUid aInterfaceImplUid);
	virtual ~CShaperFactory() {}
	};

// TFontFileIndex (the server's per-session font-file index entry) is declared
// by the genuine SERVER.H, so it is not repeated here.

/** The font store FBSERV owns (FNTSTR). */
class CFontStore : public CBase
	{
public:
	IMPORT_C static CFontStore* NewL(RHeap* aHeap);
	IMPORT_C ~CFontStore();

	IMPORT_C void LoadFontsAtStartupL();
	IMPORT_C void InstallRasterizerL(COpenFontRasterizer* aRasterizer);
	IMPORT_C void InstallShaperFactoryL(CShaperFactory* aShaperFactory);

	IMPORT_C TBool HaveTypefaceFamilyName(const TDesC& aName) const;

	IMPORT_C TInt GetNearestFontToDesignHeightInTwips(CFont*& aFont,
		const TFontSpec& aFontSpec);
	IMPORT_C TInt GetNearestFontToDesignHeightInPixels(CFont*& aFont,
		const TFontSpec& aFontSpec);
	IMPORT_C TInt GetNearestFontToMaxHeightInTwips(CFont*& aFont,
		const TFontSpec& aFontSpec,TInt aMaxHeight);
	IMPORT_C TInt GetNearestFontToMaxHeightInPixels(CFont*& aFont,
		const TFontSpec& aFontSpec,TInt aMaxHeight);
	IMPORT_C TInt GetFontById(CFont*& aFont,TUid aUid,TAlgStyle& aAlgStyle);
	IMPORT_C TInt ReleaseFont(CFont* aFont);

	IMPORT_C TInt DeleteSessionCache(TInt aSessionHandle);
	IMPORT_C void CleanupCacheOnFbsSessionTermination(TInt aSessionHandle);
	IMPORT_C TInt RemoveFile(TUid aFileUid);
	IMPORT_C TUid AddFileL(const TDesC& aFileName);

	// Typeface enumeration and per-typeface height/bitmap-type queries, also
	// FNTSTR's.  With no fonts loaded there are zero typefaces, so the enum
	// queries answer "none" and the height queries answer KErrNotFound (which
	// SERVER.CPP's handlers return to the client unchanged).
	IMPORT_C TInt NumTypefaces() const;
	IMPORT_C void TypefaceSupport(TTypefaceSupport& aTypefaceSupport,TInt aIndex) const;
	IMPORT_C TInt FontHeightInTwips(TInt aTypefaceIndex,TInt aFontSizeInTwips) const;
	IMPORT_C TInt FontHeightInPixels(TInt aTypefaceIndex,TInt aFontSizeInPixels) const;
	IMPORT_C void SetDefaultBitmapType(TGlyphBitmapType aType);
	IMPORT_C TGlyphBitmapType DefaultBitmapType() const;

	// Linked typefaces (font families built from several typefaces).  Nothing
	// can be linked without fonts, so creation/update refuse and lookup reports
	// KErrNotFound.
	IMPORT_C TInt CreateLinkedTypeface(const TLinkedTypefaceSpecificationArgs& aSpec,
		TInt aSessionHandle,TInt& aId);
	IMPORT_C void GetLinkedTypefaceL(TLinkedTypefaceSpecificationArgs& aSpec);
	IMPORT_C void UpdateLinkedTypefaceL(const TLinkedTypefaceSpecificationArgs& aSpec);

	/** Twips per 1000 pixels, used for the font height it hands to clients. */
	TInt iKPixelHeightInTwips;
	/** Device width in pixels, written by FBSCLI's screen-info handler. */
	TInt iKPixelWidthInTwips;
	};

#endif
