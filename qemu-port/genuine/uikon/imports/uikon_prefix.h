// uikon_prefix.h -- PORT GLUE, not upstream source.
//
// Force-included (-include) into every UIKON/CONE translation unit.
//
// The genuine per-component headers in this tree were written against a
// finished epoc32/include: e.g. uilaf/inc/lafmain.h derives from
// MFormCustomDraw without including the header that declares it, and
// uigraphicsutils/gulinc/GULALIGN.H names CParaFormat::TAlignment the same way.
// On the original SDK the including application had always pulled those in
// first.  This port has no such application, so the substitute declarations for
// the absent libraries are made visible up front -- the same "prefix header"
// role the real epoc32/include played.  Nothing here shadows a real tree
// header; every file included is one of genuine/uikon/imports/inc.
#ifndef __UK_UIKON_PREFIX_H__
#define __UK_UIKON_PREFIX_H__

#include <e32std.h>
#include <e32base.h>

// Absent-library declarations, in dependency order.
#include <babitflags.h>          // BAFL   TBitFlags
#include <badesca.h>             // BAFL   descriptor arrays
#include <baerrhan.h>            // BAFL   SExtendedError / CBaActiveScheduler
#include <mparser.h>             // BAFL   TParam / CParser
#include <txtfrmat.h>            // ETEXT  TCharFormat
#include <frmtlay.h>             // ETEXT  CParaFormat / format layers
#include <vwsdef.h>              // VWS    TVwsViewId / TVwsViewEvent
#include <viewclipartner.h>      // VWS    CVwsSessionWrapper / observer
#include <apadef.h>              // APPARC TApaCommand / TApaAppCapability
#include <ecom.h>                // ECOM   REComSession / plug-in listing
#include <apparc.h>              // APPARC application/document/process
#include <apacmdln.h>            // APPARC launch command line
#include <apaidpartner.h>        // APPARC embedded-document partner
#include <apgcli.h>              // APPARC RApaLsSession
#include <apgtask.h>             // APPARC task list
#include <apgaplst.h>            // APPARC app list
#include <apgwgnam.h>            // APPARC window-group name
#include <apgicnfl.h>            // APPARC icons
#include <apfdef.h>              // APPARC app factory / fs monitor
#include <messagewindow.h>       // WSERV  RMessageWindow
#include <barsread.h>            // BAFL   TResourceReader / RResourceReader
#include <barsc.h>               // BAFL   RResourceFile / CResourceFile
#include <bautils.h>             // BAFL   BaflUtils
#include <savenotf.h>            // BAFL   MShutdownEventObserver
#include <babackup.h>            // BAFL   backup session wrapper
#include <asshdalarm.h>          // ASSHD  alarm server / TAlarmId
#include <asaltdefs.h>           // ASALT  alarm alert server opcodes
#include <fepbase.h>             // FEPBASE FEP global settings
#include <txtrich.h>             // ETEXT  CRichText
#include <s32stor.h>             // ESTOR  RBuf*Stream (buffer streams)

#endif // __UK_UIKON_PREFIX_H__
