// eikalert_prefix.h -- PORT GLUE, not upstream source.
// Force-included (-include) into the EIKSVUI translation units (same role as
// genuine/eikdlg/imports/eikdlg_prefix.h): the genuine sources assume a
// finished epoc32/include.  Declaration-only port glue; nothing in the
// EIKALERT/EIKSVUI export tables mangles these names.  Kept inside this
// chunk's imports/ only.
#ifndef __AK_EIKALERT_PREFIX_H__
#define __AK_EIKALERT_PREFIX_H__

// FEPBASE types the genuine editors_api headers (eikseced.h via
// aknQueryControl.h/Aknnumseced.h) require that the shared uikon fepbase.h
// substitute does not declare.  Declared FIRST: the prefix's own includes
// pull eikseced.h in.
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

// The genuine APPARC.H in this tree does not declare MSaveObserver, but the
// genuine LAFSHUT.H/EikLafShutStarter.h use it (same declaration as the
// eikctl prefix; nothing here includes avkon's msaveobserver.h substitute).
class MSaveObserver
    {
public:
    enum TSaveType { ESave = 0, EAutoSave, EExitSave };
    virtual void SaveL(TSaveType aSaveType) = 0;
    };

// TPowerState/EPwStandby (powertype.h): the power-framework header is not
// part of this workspace's package set; the value only feeds a link-stub
// shutdown path (EikLafShutStarter passes it through untouched).  Declared
// BEFORE <savenotf.h>, whose MShutdownEventObserver signature uses it.
enum TPowerState { EPwSleep = 0, EPwStandby };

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
#include <messagewindow.h>
#include <savenotf.h>            // BAFL   MShutdownEventObserver
#include <aknquerydialog.h>
#include <aknlistloadertfx.h>
#include <aknphysics.h>

// E32COMM's StartC32 (CommServer startup): the uikon c32comm.h shim declares
// nothing because the uikon sources never call it; EIKSRVUI.CPP does.  The
// c32 provider is not resident, so the call resolves to a port stub.
IMPORT_C TInt StartC32();

// KFeatureIdShowPanics (featureuidshrh): the feature-id header is not part
// of this workspace's package set; FeatureManager is a port stub, so the
// value is irrelevant here.
enum { KFeatureIdShowPanics = 0 };

// E32COMM's StartC32 (CommServer startup): the uikon c32comm.h shim declares
// nothing because the uikon sources never call it; EIKSRVUI.CPP does.  The
// c32 provider is not resident, so the call resolves to a port stub.
IMPORT_C TInt StartC32();

#endif
