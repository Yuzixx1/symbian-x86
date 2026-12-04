// eikdlg_prefix.h -- PORT GLUE, not upstream source.
// Force-included (-include) into every EIKDLG/EIKCDLG translation unit, the
// same role genuine/uikon/imports/uikon_prefix.h and avkon_prefix.h play for
// their layers: the genuine sources assume a finished epoc32/include.
#ifndef __AK_EIKDLG_PREFIX_H__
#define __AK_EIKDLG_PREFIX_H__

// FEPBASE types the genuine editors_api headers (eikseced.h via
// aknQueryControl.h/Aknnumseced.h) require that the shared uikon fepbase.h
// substitute does not declare.  Declared FIRST: the prefix's own includes pull
// eikseced.h in.  Declaration-only port glue; nothing in the EIKDLG/EIKCDLG
// export tables mangles these names.  Kept inside this chunk's imports/ only.
class MFepInlineTextFormatRetriever;
class MFepPointerEventHandlerDuringInlineEdit;
class MCoeFepAwareTextEditor
	{
public:
	// CState lives on the Extension1 interface; keep the injected-class-name
	// unambiguous for the unqualified CState uses in eikseced.h.
	};
class MCoeFepAwareTextEditor_Extension1
	{
public:
	class CState;
	};
typedef MCoeFepAwareTextEditor_Extension1::CState CState;

// Types the genuine APPARC umbrella (apadoc.h) declares methods against but
// whose defining headers are absent from this tree (apgctl's CApaCommandLine
// / TApaEmbeddabilityFilter).  Forward declarations keep apadoc.h parsing;
// the uikon apgcli.h stub then satisfies the callers.
class CApaCommandLine;
class TApaEmbeddabilityFilter;

#include <e32std.h>
#include <e32base.h>
#include <babitflags.h>
#include <badesca.h>
#include <baerrhan.h>
#include <barsread.h>
#include <txtfrmat.h>
#include <frmtlay.h>
#include <apadef.h>
#include <apparc.h>
#include <apgcli.h>
#include <aknform.h>
#include <aknquerydialog.h>
#include <aknlistloadertfx.h>
#include <akntransitionutils.h>
#include <aknphysics.h>
#include <messagewindow.h>

// CEikCaptionedControl derives from MCoeCaptionRetrieverForFep (defined in
// the absent FEPBASE).  Full definition only after the e32 includes above
// (the method takes TDes&); every source TU includes eikcapc.h after the
// prefix, so the base class is complete in time.
class MCoeCaptionRetrieverForFep
	{
public:
	virtual void GetCaptionForFep(TDes& aCaption) const = 0;
protected:
	virtual ~MCoeCaptionRetrieverForFep() {}
	};
#endif
