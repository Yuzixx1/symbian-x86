// fntstr_gap.cpp -- def-drift forwarding thunks for the genuine FNTSTR.DLL.
//
// FNTSTR.DLL (built by genuine/fonts/fntstr/build_fntstr.py from
// upstream-symbian/oss.FCL.sf.os.textandloc fontstore) is now the external
// font-store provider: the local fntstore_stub.cpp substitute is gone and
// the IAT binds against fntstr2U.def ordinals. A few fbscli call sites
// predate the genuine prototypes and emit mangled names FNTSTR does not
// export:
//
//   SetBaselineShift / SetScalingOption  legacy TInt arguments; FNTSTR takes
//                                       the scoped TBaselineShift /
//                                       TScalingOption enums (def @171/172).
//   AddTypefaceAtBackL / AddLinkedTypefaceGroupL
//                                       callers pass const& (RK26 / RK20);
//                                       FNTSTR takes non-const& (def @185,
//                                       @187).
//   TLinkedTypefaceSpecificationArgs()  implicit default ctor, not in the
//                                       def; zero-filled as the in-tree
//                                       substitute did.
//   TAlgStyle(const&)                   implicit copy ctor; only the default
//                                       ctor is exported (def @53/@54).
//   CBitmapFont::GetCharacterData       legacy (TInt, TUint) call sites;
//                                       FNTSTR exports (TInt, TInt) @67.
//
// Each thunk carries the legacy mangled name as an asm label and forwards to
// the genuine FNTSTR entry point. The builder compiles this unit into every
// module of the chunk; unreferenced thunks stay dead locals. There is no
// libc in this freestanding -m32 build, hence the local byte helpers.

#include <e32std.h>
#include <fntstore.h>

static void GapFill(TAny* aDst, TUint8 aValue, TUint aBytes)
	{
	TUint8* p = static_cast<TUint8*>(aDst);
	while (aBytes--) *p++ = aValue;
	}

static void GapCopy(TAny* aDst, const TAny* aSrc, TUint aBytes)
	{
	TUint8* d = static_cast<TUint8*>(aDst);
	const TUint8* s = static_cast<const TUint8*>(aSrc);
	while (aBytes--) *d++ = *s++;
	}

void FntstrGap_SetBaselineShift(CLinkedTypefaceGroup* aSelf, TInt aShift)
    __asm__("_ZN20CLinkedTypefaceGroup16SetBaselineShiftEi");
void FntstrGap_SetBaselineShift(CLinkedTypefaceGroup* aSelf, TInt aShift)
	{ aSelf->SetBaselineShift(static_cast<CLinkedTypefaceGroup::TBaselineShift>(aShift)); }

void FntstrGap_SetScalingOption(CLinkedTypefaceGroup* aSelf, TInt aOption)
    __asm__("_ZN20CLinkedTypefaceGroup16SetScalingOptionEi");
void FntstrGap_SetScalingOption(CLinkedTypefaceGroup* aSelf, TInt aOption)
	{ aSelf->SetScalingOption(static_cast<CLinkedTypefaceGroup::TScalingOption>(aOption)); }

void FntstrGap_AddTypefaceAtBack(CLinkedTypefaceSpecification* aSelf,
	const CLinkedTypefaceElementSpec& aTypeface)
    __asm__("_ZN28CLinkedTypefaceSpecification18AddTypefaceAtBackLERK26CLinkedTypefaceElementSpec");
void FntstrGap_AddTypefaceAtBack(CLinkedTypefaceSpecification* aSelf,
	const CLinkedTypefaceElementSpec& aTypeface)
	{ aSelf->AddTypefaceAtBackL(const_cast<CLinkedTypefaceElementSpec&>(aTypeface)); }

void FntstrGap_AddLinkedTypeface(CLinkedTypefaceSpecification* aSelf,
	const CLinkedTypefaceGroup& aGroup)
    __asm__("_ZN28CLinkedTypefaceSpecification23AddLinkedTypefaceGroupLERK20CLinkedTypefaceGroup");
void FntstrGap_AddLinkedTypeface(CLinkedTypefaceSpecification* aSelf,
	const CLinkedTypefaceGroup& aGroup)
	{ aSelf->AddLinkedTypefaceGroupL(const_cast<CLinkedTypefaceGroup&>(aGroup)); }

void FntstrGap_SpecArgsDefaultCtor(TLinkedTypefaceSpecificationArgs* aSelf)
    __asm__("_ZN32TLinkedTypefaceSpecificationArgsC1Ev");
void FntstrGap_SpecArgsDefaultCtor(TLinkedTypefaceSpecificationArgs* aSelf)
	{ GapFill(aSelf, 0, sizeof(TLinkedTypefaceSpecificationArgs)); }

void FntstrGap_TAlgStyleCopy(TAlgStyle* aSelf, const TAlgStyle& aStyle)
    __asm__("_ZN9TAlgStyleC1ERKS_");
void FntstrGap_TAlgStyleCopy(TAlgStyle* aSelf, const TAlgStyle& aStyle)
	{ GapCopy(aSelf, &aStyle, sizeof(TAlgStyle)); }

void FntstrGap_GetCharacterData(const CBitmapFont* aSelf, TInt aSession,
	TUint aCode, TOpenFontCharMetrics& aMetrics, const TUint8*& aBitmap)
    __asm__("_ZNK11CBitmapFont16GetCharacterDataEijR20TOpenFontCharMetricsRPKh");
void FntstrGap_GetCharacterData(const CBitmapFont* aSelf, TInt aSession,
	TUint aCode, TOpenFontCharMetrics& aMetrics, const TUint8*& aBitmap)
	{ aSelf->GetCharacterData(aSession, static_cast<TInt>(aCode), aMetrics, aBitmap); }
