// lafbtgpc_glue.cpp -- PORT GLUE (genuine/eikctl/imports), not upstream source.
//
// Genuine bodies for the two uiklaf (EIKCOCTLLAF) exports that EIKBTGPC.CPP
// calls; EIKBTGPC.CPP is compiled into EIKCOCTL.DLL and, as an EIKCORE
// "extra", into EIKCORE.DLL as well.  The port has no uiklaf provider DLL,
// so the stub pass had linked zero-returning stubs for both:
//
//   LafButtonGroupContainer::ButtonType(aUse) -> 0 == EEikBgToolBar
//
// With that stub every CEikButtonGroupContainer::NewL(TUse) -- even
// aUse == ECba, the alert dialog's softkey CBA on resource
// R_AKN_NOTIFYUI_BUTTONS -- took EikButtonGroupFactory's EEikBgToolBar
// branch and constructed a CEikToolBar.  CEikToolBar parses the resource
// with the TBAR struct (WORD,WORD,BYTE,LONG,WORD count, per item four
// WORDs then the control's own fields), hands the remaining bytes to a
// control ctor whose LTEXT read walks past the end of the 35-byte CBA
// buffer, and the reader panics BAFL 4 (EBafPanicResourceReaderEndExceeded)
// in EIKSRVS::EikAppUiServerThread.  With the genuine switch the factory
// takes the EEikBgCba branch, constructs CEikCba, and its
// ConstructFromResourceL consumes the CBA/CBA_BUTTON layout exactly.
//
// The bodies below transcribe uiklaf/src/LAFBTGPC.CPP (upstream, read-only)
// verbatim; the enumerators are spelled as local constants because this
// translation unit deliberately carries no header dependencies -- the
// eikctl and uikon chunk builds give imports/*.cpp different include
// trees, and the port copy in genuine/uikon/imports is a symlink to this
// file.  Values, from the genuine headers:
//   SLafButtonGroupContainer::TUse (lafpublc.h):
//     EView=0, EDialog=1, EToolbar=2, ECba=3, EDialogButtons=4
//   TEikStockButtonGroupControls (eikon.hrh):
//     EEikBgToolBar=0, EEikBgButtonPanel=1, EEikBgCba=2
//   SLafButtonGroupContainer::TLocation (lafpublc.h):
//     EInternal=0, EExternal=1

enum
    {
    LAfGlueView = 0, LAfGlueDialog = 1, LAfGlueToolbar = 2,
    LAfGlueCba = 3, LAfGlueDialogButtons = 4,
    LAfGlueBgToolBar = 0, LAfGlueBgButtonPanel = 1, LAfGlueBgCba = 2,
    LAfGlueInternal = 0, LAfGlueExternal = 1
    };

class LafButtonGroupContainer
    {
public:
    static int ButtonType(int aUse);
    static int Location(int aUse);
    };

int LafButtonGroupContainer::ButtonType(int aUse)
    {
    switch (aUse)
        {
    case LAfGlueView:
        return LAfGlueBgToolBar;
    case LAfGlueDialog:
        return LAfGlueBgButtonPanel;
    case LAfGlueToolbar:
        return LAfGlueBgToolBar;
    case LAfGlueCba:
        return LAfGlueBgCba;
    case LAfGlueDialogButtons:
        return LAfGlueBgButtonPanel;
    default:
        return LAfGlueBgToolBar;
        }
    }

int LafButtonGroupContainer::Location(int aUse)
    {
    int location;
    switch (aUse)
        {
    case LAfGlueView:
        location = LAfGlueExternal;
        break;
    case LAfGlueDialog:
        location = LAfGlueInternal;
        break;
    case LAfGlueToolbar:
        location = LAfGlueExternal;
        break;
    case LAfGlueCba:
        location = LAfGlueExternal;
        break;
    case LAfGlueDialogButtons:
        location = LAfGlueInternal;
        break;
    default:
        location = LAfGlueExternal;
        break;
        }
    return location;
    }
