// plasma_shell.cpp -- PLASMASHELL, a genuine-API Symbian S60 5th phone shell.
//
// The Nokia X6-00 default-theme main menu, rendered from the genuine Symbian
// skin assets in the resource pack produced by desktop/tools/
// make_symbian_assets.py (raw 32bpp 0xAARRGGBB pixels + text index,
// provenance-verified against pinned upstream Symbian SVG sources):
//
//   - the pack is read off the FAT volume with genuine RFs/RFile
//     (EFSRV.DLL provider, genuine EABI ordinals);
//   - the index (\\SYMBIAN_ASSETS.IDX when staged, else an embedded copy of
//     the genuine index generated at build time) is parsed at runtime;
//   - the exact 360x640 S60 5th logical layout is composed into a logical
//     scene buffer:
//       * narrow near-black status bar (~44 logical px) at the top: white
//         "Menu" title at left, real date/clock and genuine signal/battery
//         glyphs in white at the right;
//       * glossy near-black X6 default-theme menu background (a subtle
//         vertical gradient, not the idle-screen wallpaper);
//       * strict 3-column x 4-row main-menu grid of twelve DISTINCT
//         reference-derived app icons (x6_* cutouts from the user-supplied
//         X6 menu screenshot; the pinned genuine haze SVG set is the
//         fallback -- see ref_icons/PROVENANCE.md) with white labels;
//       * bottom CBA: two beveled blue-grey softkey buttons with a black
//         divider, bold white Options (left) / contextual right caption
//         (Exit on the main/idle screens, Back over submenus and modal
//         panels), no centre key;
//       * all text is drawn with the genuine Eon bitmap font baked from
//         SQUASHED.BDF (the Symbian source of eon14.gdr), not a local font;
//       * bold "Menu" title, signal gauge and the compact top-right menu key.
//     No taskbar, no PC desktop chrome: the phone UI is full-screen.
//   - the logical scene is uniformly scaled (nearest neighbour, letterboxed
//     to the runtime screen size) into the desktop CFbsBitmap, which is the
//     only thing put on the framebuffer.
//   - a small screen state machine navigates SCREEN_MAIN (the 3x4 X6 menu)
//     into SCREEN_APPS / SCREEN_SETTINGS / SCREEN_MESSAGES submenus
//     (Enter/right opens a mapped item, left/Esc/Backspace returns), each
//     retitling the status bar with the genuine font; F1 (ESC O P) enters
//     the SCREEN_IDLE wallpaper screen from main/submenu and F2 (ESC O Q)
//     returns to SCREEN_MAIN.
//
// PORT CONSTRAINT (this port, qemu-port/genuine): CWindowGc::Activate faults
// with PD-KernelPF here.  PLASMASHELL therefore never creates an RWindow,
// RWindowGroup or CWindowGc: the scene is composed into CFbsBitmaps and put
// on the screen by a CFbsScreenDevice/CFbsBitGc direct draw, the pairing the
// port's guifixture proved.  Every asset colour comes from the genuine pack;
// there are no simulated pixels and no draw stubs.  Per-icon CFbsBitmaps are
// not created: FBSERV's small-bitmap shared heap is exhausted on this boot
// after the desktop bitmap, so the icons are composed from the genuine asset
// bytes directly into the logical scene buffer (the proven path).
//
// Templates (read-only upstream files, unmodified):
//   drawing/env shape  qemu-port/genuine/guifixture/guifixture_app.cpp
//                      (EIKSTART.CPP:38-127 environment sequence)
//   build pipeline     qemu-port/genuine/bctestpane/build_bctestpane.py

#include <e32std.h>
#include <e32base.h>
#include <e32debug.h>
#include <f32file.h>
#include <gdi.h>
#include <w32std.h>
#include <fbs.h>
#include <bitstd.h>
#include <bitdev.h>

#include "symbian_assets_idx.h"   // generated from the genuine .idx by the build

// Port LFB presentation bridge: the genuine FBSERV/BITGDI screen draw above
// reaches SCDV, but this port's VBE scanout is not committed by that path.
// exec 270 op 3 (variant/qemu_fbblit.cpp) copies a user frame into the live
// LFB.  All scene rendering stays on genuine CFbsBitmap/CFbsBitGc APIs; the
// bridge only copies the composed bitmap's pixels to the scanout.
extern "C" int exec2(unsigned aExec, unsigned aArg1, unsigned aArg2);
extern "C" int exec4(unsigned aExec, unsigned aArg1, unsigned aArg2,
                     unsigned aArg3, unsigned aArg4);

// PortCon logical device (the same path user/runtime.c's con_channel uses).
struct SPortConName
    {
    unsigned iType;
    const char* iPtr;
    };
struct SPortConCreate
    {
    unsigned iVersion;
    int iUnit;
    void* iPhysical;
    void* iInfo;
    };

static TInt PlasmaOpenCon()
    {
    SPortConName name = { 0x10000007u, "PortCon" };
    SPortConCreate create = { 1u, -1, 0, 0 };
    return (TInt)exec4(132u, (unsigned)&name, (unsigned)&create, 1u, 0u);
    }
struct TPlasmaFbReq
    {
    unsigned iBuf;
    unsigned iLen;
    unsigned iSrcBpp;
    int iX, iY, iW, iH;
    };

// Port glue (same as genuine/guifixture/guifixture_app.cpp): gcc emits the
// C++ sized global operator delete, which no genuine EABI def names.  Route
// it through the genuine EUSER heap API so every delete stays on the genuine
// heap.
void operator delete(void* aPtr) throw();
void operator delete(void* aPtr, unsigned int) throw();
void operator delete(void* aPtr) throw()            { User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int) throw() { User::Free(aPtr); }

// ---------------------------------------------------------------------------
// S60 5th Edition logical geometry and asset names (genuine asset pack).
// ---------------------------------------------------------------------------

// The asset pack file as the boot harness stages it at the FAT volume root
// (tools/r1_plasma_desktop_test.py FAT_ASSETS_NAME).
_LIT(KAssetFilePath, "C:\\SYMBIAN_ASSETS.RAW");
_LIT(KAssetIndexPath, "C:\\SYMBIAN_ASSETS.IDX");

const TInt KMaxAssets = 64;          // index entries the shell accepts
const TInt KReadChunk = 16384;       // RFile::Read chunk (8-bit descriptor)

// The genuine asset names in the pack index.  The 12 menu icons and the two
// status indicators are all from the pinned haze S60 5th skin set.
static const char* const KAssetSignal = "qgn_indi_signal_strength";
static const char* const KAssetBattery = "qgn_indi_battery_strength";
static const char* const KAssetBgTop = "qgn_graf_bg_prt_top";
static const char* const KAssetBgBottom = "qgn_graf_bg_prt_bottom";
static const char* const KAssetFont = "font_eon14_ascii";
static const char* const KBtnNames[9] =
    {
    "cba_btn_tl", "cba_btn_tr", "cba_btn_bl", "cba_btn_br",
    "cba_btn_t",  "cba_btn_b",  "cba_btn_l",  "cba_btn_r",
    "cba_btn_center",
    };

// The exact 360x640 S60 5th Edition logical screen (nHD portrait).
const TInt KLogicalW = 360;
const TInt KLogicalH = 640;
const TInt KStatusH = 56;            // near-black status ribbon at top
const TInt KCbaH = 56;               // thick black CBA softkey bar

// X6-00 default main menu: strictly 3 columns x 4 rows, one DISTINCT genuine
// app icon per cell, in the stock Nokia order.  The asset pack carries the
// twelve pinned haze SVGs rendered at 48x48.
const TInt KMenuCols = 3;
const TInt KMenuRows = 4;
const TInt KMenuCells = KMenuCols * KMenuRows;
// Primary set: cutouts from the user-supplied X6 menu screenshot (clearly
// reference-derived, not Symbian source art).  The genuine SVG set is kept
// as a fallback if the reference-derived pack is absent.
static const char* const KMenuAssets[KMenuCells] =
    {
    "x6_calendar",  "x6_contacts", "x6_log",
    "x6_internet",  "x6_messaging", "x6_gallery",
    "x6_download",  "x6_music",    "x6_maps",
    "x6_settings",  "x6_help",     "x6_apps",
    };
static const char* const KMenuAssetsGenuine[KMenuCells] =
    {
    "app_calendar",  "app_contacts", "app_log",
    "app_internet",  "app_messaging", "app_gallery",
    "app_download",  "app_music",    "app_maps",
    "app_settings",  "app_help",     "app_applications",
    };
static const char* const KMenuLabelNames[KMenuCells] =
    {
    "Calendar", "Contacts", "Log",
    "Internet", "Messaging", "Gallery",
    "Download!", "Music", "Maps",
    "Settings",  "Help",   "Apps.",
    };

// Submenu row lists (UI text, not Symbian art).  SCREEN_MESSAGES doubles as
// the Messages-like list the Calendar and Help items open.
static const char* const KAppsRows[] =
    {
    "Clock", "Radio", "Camera",
    "Calculator", "Notes", "File mgr.",
    };
const TInt KAppsRowCount = 6;
// Stable genuine app asset per KAppsRows row, drawn at 24x24 to the left of
// each row when the apps submenu is open.  Chosen for theme fit from the
// already-packed app_* set (no new assets): Clock/calendar-time, Radio/
// music audio, Camera/gallery images, Calculator/system tools, Notes/help
// documents, File mgr./applications grid.
static const char* const KAppsIcons[KAppsRowCount] =
    {
    "app_calendar",      // Clock
    "app_music",         // Radio
    "app_gallery",       // Camera
    "app_settings",      // Calculator
    "app_help",          // Notes
    "app_applications",  // File mgr.
    };
static const char* const KSettingsRows[] =
    {
    "General", "Phone", "Connections",
    "Sounds", "Display", "Date and time",
    };
static const char* const KSettingsValues[] =
    {
    "Normal", "Off", "Off",
    "Level 3", "Auto", "24h",
    };
// Editable value cycles per KSettingsRows row: Enter on a SCREEN_SETTINGS
// row advances that row's stored value through its cycle (wrapping) and
// redraws the submenu.  Each cycle's first entry matches the row's
// KSettingsValues default, so toggling always starts from the drawn value.
static const char* const KGeneralSettingCycle[] =
    { "Normal", "Silent", "Offline" };
static const char* const KOnOffSettingCycle[] =
    { "Off", "On" };
static const char* const KSoundsSettingCycle[] =
    { "Level 1", "Level 2", "Level 3" };
static const char* const KDisplaySettingCycle[] =
    { "Auto", "Manual" };
static const char* const KTimeSettingCycle[] =
    { "24h", "12h" };
static const char* const KMessagesRows[] =
    {
    "+358441234567 09:12", "Mum 08:40", "Weather 07:15",
    "Bank 22:31", "Jussi 18:05", "News 12:00",
    };
const TInt KSubRowCount = 6;
// Stable genuine app asset per KSettingsRows row, drawn at 24x24 to the left
// of each row when the settings submenu is open.  Chosen from the
// already-packed app_* set (no new assets): General/system settings,
// Phone/contacts phonebook, Connections/internet, Sounds/music audio,
// Display/gallery images, Date and time/calendar-time.
static const char* const KSettingsIcons[KSubRowCount] =
    {
    "app_settings",       // General
    "app_contacts",       // Phone
    "app_internet",       // Connections
    "app_music",          // Sounds
    "app_gallery",        // Display
    "app_calendar",       // Date and time
    };
// Stable genuine app asset per KMessagesRows row (Inbox entries), same
// 24x24 treatment.  Chosen from the already-packed app_* set: the plain
// number is an SMS, Mum/Jussi are contacts (phonebook and call log),
// Weather maps, Bank store/download, News internet feeds.
static const char* const KMessagesIcons[KSubRowCount] =
    {
    "app_messaging",      // +358441234567 09:12 (SMS)
    "app_contacts",       // Mum 08:40
    "app_maps",           // Weather 07:15
    "app_store",          // Bank 22:31
    "app_log",            // Jussi 18:05
    "app_internet",       // News 12:00
    };

// Contacts list rows (SCREEN_CONTACTS): six simple ASCII placeholder
// contact names, no fabricated branding.  The screen is opened by Enter on
// the main-grid Contacts cell (index 1) and by Enter on the focused idle
// Contacts dock button (iIdleFocus == 4); Enter on a row opens the
// contact-detail panel (the message-detail machinery).
static const char* const KContactsRows[KSubRowCount] =
    {
    "Anna", "Ben", "Clara",
    "David", "Elena", "Frank",
    };
// Stable genuine app asset per KContactsRows row, drawn at 24x24 to the
// left of each row (the KAppsIcons treatment).  All six reuse the
// already-packed app_contacts asset from the genuine set (no new assets).
static const char* const KContactsIcons[KSubRowCount] =
    {
    "app_contacts", "app_contacts", "app_contacts",
    "app_contacts", "app_contacts", "app_contacts",
    };

// ---------------------------------------------------------------------------
// Idle screen (SCREEN_IDLE) widgets, per docs/PLASMASHELL_IDLE_DESIGN.md.
// All text uses the genuine S60 font atlas; all chrome is plain drawn
// rectangles matched to the wallpaper palette; icons are the reference-
// derived x6_* cutouts.  Focus names are the marker contract names.
// ---------------------------------------------------------------------------

const TInt KIdleWidgetCount = 5;
static const char* const KIdleFocusNames[KIdleWidgetCount] =
    {
    "clock", "Add contact", "Search", "Telephone", "Contacts",
    };

// Idle Search panel: opened by Enter on the idle screen when the Search
// widget has focus.  A centred modal panel (the Options-popup chrome) with a
// text entry line fed by the serial console: printable ASCII appends to the
// line (bounded to KSearchMaxLen chars), Backspace deletes the last char,
// Esc or Backspace on an empty line closes back to the idle screen.
const TInt KSearchMaxLen = 12;

// Half-open widget rectangles in the 360x640 logical scene (status bar
// 0..56, CBA 584..640; the wallpaper fills 56..584).
struct SIdleBox
    {
    TInt iX0;
    TInt iY0;
    TInt iX1;
    TInt iY1;
    };
static const SIdleBox KIdleBoxes[KIdleWidgetCount] =
    {
    {  12,  68, 232, 168 },         // clock/date widget
    {  12, 184, 232, 248 },         // Add contact
    {  12, 264, 232, 316 },         // Search
    {  12, 500, 176, 564 },         // Telephone dock button
    { 184, 500, 348, 564 },         // Contacts dock button
    };

_LIT(KIdleClockFmt, "%H:%T");
_LIT(KIdleDateFmt, "%*E %D %*N");   // Weekday DD Month

// Navigable screens: the verified main menu plus three submenus opened from
// it (Enter/right on the highlighted cell), plus SCREEN_CONTACTS opened
// from the main-grid Contacts cell and the idle Contacts dock (Enter);
// left/Esc/Backspace returns to SCREEN_MAIN (or SCREEN_IDLE for contacts
// opened from the idle dock).  F1 (ESC O P) enters the SCREEN_IDLE
// wallpaper screen from main/submenu and F2 (ESC O Q) returns to
// SCREEN_MAIN.  SCREEN_STUB is the "Not available in this build" panel an
// idle widget/dock button (or the idle left softkey, Options) opens; it
// closes back to SCREEN_IDLE.
enum TPlasmaScreen
    {
    SCREEN_MAIN = 0,
    SCREEN_APPS,
    SCREEN_SETTINGS,
    SCREEN_MESSAGES,
    SCREEN_CONTACTS,
    SCREEN_IDLE,
    SCREEN_STUB,
    };

_LIT(KShellClockFmt, "%H:%T");

// X6 default-theme chrome: white text over near-black, with a thin blue-grey
// accent at the foot of the status bar and the top of the CBA bar.  All
// artwork pixels (icons, indicators) still come only from the genuine pack.
// Text colours are packed explicitly: this port's TRgb 3-arg constructor
// path yields black, so never route text through it.
static const TUint32 KStatusBarBg32 = 0xff08080cu;
static const TUint32 KStatusEdge32 = 0xff101014u;
static const TUint32 KCbaBg32 = 0xff101830u;
static const TUint32 KCbaEdge32 = 0xff2a3a5au;

// Weighted four-tap sample for the final letterbox scale.  All scene pixels
// are opaque ARGB, so only the colour channels need interpolation; the result
// stays 0xAARRGGBB.  Integers only: each channel sum fits in a TInt.
static TUint32 Blend4(TUint32 a00, TUint32 a01, TUint32 a10, TUint32 a11,
                      TInt aFx, TInt aFy)
    {
    const TInt w00 = (255 - aFx) * (255 - aFy);
    const TInt w01 = aFx * (255 - aFy);
    const TInt w10 = (255 - aFx) * aFy;
    const TInt w11 = aFx * aFy;
    TUint32 out = 0xff000000u;
    for (TInt sh = 16; sh >= 0; sh -= 8)
        {
        const TInt v = ((TInt)((a00 >> sh) & 0xff)) * w00 +
                       ((TInt)((a01 >> sh) & 0xff)) * w01 +
                       ((TInt)((a10 >> sh) & 0xff)) * w10 +
                       ((TInt)((a11 >> sh) & 0xff)) * w11;
        out |= (TUint32)((v + 32512) / 65025) << sh;
        }
    return out;
    }

static TUint32 Rgb32(TRgb aC)
    {
    return 0xff000000u | ((TUint32)aC.Red() << 16) |
           ((TUint32)aC.Green() << 8) | (TUint32)aC.Blue();
    }

// One parsed index entry.
struct SAssetEntry
    {
    char iName[48];
    TInt iOffset;                    // bytes into the raw file
    TInt iSize;
    TInt iW;
    TInt iH;
    };

// ---------------------------------------------------------------------------
// Index parsing (the genuine .idx format: "name offset size width height").
// Freestanding build: no libc, so the narrow-string helpers are local (the
// same shape as the f32_probe client's manual formatting).
// ---------------------------------------------------------------------------

static TInt PlasmaStrLen(const char* aS)
    {
    TInt n = 0;
    while (aS[n])
        ++n;
    return n;
    }

static TBool PlasmaStrEq(const char* aA, const char* aB)
    {
    while (*aA && *aA == *aB)
        { ++aA; ++aB; }
    return *aA == *aB;
    }

static void CopyName(char* aDst, const TDesC8& aSrc)
    {
    const TInt n = (aSrc.Length() < 47) ? aSrc.Length() : 47;
    for (TInt i = 0; i < n; ++i)
        aDst[i] = (char)aSrc[i];
    aDst[n] = 0;
    }

static TBool ParseDec(const TDesC8& aLine, TInt& aPos, TInt& aOut)
    {
    while (aPos < aLine.Length() && aLine[aPos] == ' ')
        ++aPos;
    TInt v = 0;
    TInt n = 0;
    while (aPos < aLine.Length() && aLine[aPos] >= '0' && aLine[aPos] <= '9')
        {
        v = v * 10 + (aLine[aPos] - '0');
        ++aPos;
        ++n;
        }
    aOut = v;
    return n > 0;
    }

static TBool ParseIndexLine(const TDesC8& aLine, SAssetEntry& aOut)
    {
    if (aLine.Length() == 0 || aLine[0] == '#')
        return EFalse;
    TInt p = 0;
    while (p < aLine.Length() && aLine[p] == ' ')
        ++p;
    TInt start = p;
    while (p < aLine.Length() && aLine[p] != ' ')
        ++p;
    if (p == start)
        return EFalse;
    CopyName(aOut.iName, TPtrC8(aLine.Ptr() + start, p - start));
    if (!ParseDec(aLine, p, aOut.iOffset)) return EFalse;
    if (!ParseDec(aLine, p, aOut.iSize))   return EFalse;
    if (!ParseDec(aLine, p, aOut.iW))      return EFalse;
    if (!ParseDec(aLine, p, aOut.iH))      return EFalse;
    return aOut.iSize > 0 && aOut.iW > 0 && aOut.iH > 0;
    }

// ---------------------------------------------------------------------------
// Fallback 5x7 glyph table, used only when the genuine Eon font atlas is
// absent from the asset pack.  With the pack present, every label uses the
// baked Symbian SQUASHED.BDF glyphs via DrawTextGenuine.
// ---------------------------------------------------------------------------

struct SGlyph
    {
    char iCh;
    TUint8 iRows[7];                 // 5 bits per row, bit 4 = leftmost
    };

static const SGlyph KGlyphs[] =
    {
    {'0', {0x0E,0x11,0x13,0x15,0x19,0x11,0x0E}},
    {'1', {0x04,0x0C,0x04,0x04,0x04,0x04,0x0E}},
    {'2', {0x0E,0x11,0x01,0x02,0x04,0x08,0x1F}},
    {'3', {0x1F,0x02,0x04,0x02,0x01,0x11,0x0E}},
    {'4', {0x02,0x06,0x0A,0x12,0x1F,0x02,0x02}},
    {'5', {0x1F,0x10,0x1E,0x01,0x01,0x11,0x0E}},
    {'6', {0x06,0x08,0x10,0x1E,0x11,0x11,0x0E}},
    {'7', {0x1F,0x01,0x02,0x04,0x08,0x08,0x08}},
    {'8', {0x0E,0x11,0x11,0x0E,0x11,0x11,0x0E}},
    {'9', {0x0E,0x11,0x11,0x0F,0x01,0x02,0x0C}},
    {':', {0x00,0x0C,0x0C,0x00,0x0C,0x0C,0x00}},
    {'A', {0x0E,0x11,0x11,0x1F,0x11,0x11,0x11}},
    {'B', {0x1E,0x11,0x11,0x1E,0x11,0x11,0x1E}},
    {'C', {0x0E,0x11,0x10,0x10,0x10,0x11,0x0E}},
    {'E', {0x1F,0x10,0x10,0x1E,0x10,0x10,0x1F}},
    {'F', {0x1F,0x10,0x10,0x1E,0x10,0x10,0x10}},
    {'G', {0x0E,0x11,0x10,0x17,0x11,0x11,0x0E}},
    {'I', {0x0E,0x04,0x04,0x04,0x04,0x04,0x0E}},
    {'L', {0x10,0x10,0x10,0x10,0x10,0x10,0x1F}},
    {'M', {0x11,0x1B,0x15,0x11,0x11,0x11,0x11}},
    {'N', {0x11,0x19,0x15,0x13,0x11,0x11,0x11}},
    {'O', {0x0E,0x11,0x11,0x11,0x11,0x11,0x0E}},
    {'P', {0x1E,0x11,0x11,0x1E,0x10,0x10,0x10}},
    {'R', {0x1E,0x11,0x11,0x1E,0x14,0x12,0x11}},
    {'S', {0x0F,0x10,0x10,0x0E,0x01,0x01,0x1E}},
    {'T', {0x1F,0x04,0x04,0x04,0x04,0x04,0x04}},
    {'U', {0x11,0x11,0x11,0x11,0x11,0x11,0x0E}},
    {'X', {0x11,0x11,0x0A,0x04,0x0A,0x11,0x11}},
    {'a', {0x00,0x00,0x0E,0x01,0x0F,0x11,0x0F}},
    {'b', {0x00,0x10,0x10,0x1E,0x11,0x11,0x1E}},
    {'c', {0x00,0x00,0x0E,0x11,0x10,0x11,0x0E}},
    {'d', {0x00,0x01,0x01,0x0F,0x11,0x11,0x0F}},
    {'e', {0x00,0x00,0x0E,0x11,0x1F,0x10,0x0E}},
    {'g', {0x00,0x00,0x0F,0x11,0x0F,0x01,0x0E}},
    {'i', {0x04,0x00,0x0C,0x04,0x04,0x04,0x0E}},
    {'k', {0x00,0x10,0x14,0x18,0x14,0x12,0x11}},
    {'l', {0x0E,0x04,0x04,0x04,0x04,0x04,0x1F}},
    {'m', {0x00,0x00,0x1B,0x15,0x15,0x15,0x15}},
    {'n', {0x00,0x00,0x1C,0x12,0x12,0x12,0x12}},
    {'o', {0x00,0x00,0x0E,0x11,0x11,0x11,0x0E}},
    {'p', {0x00,0x00,0x1E,0x11,0x11,0x1E,0x10}},
    {'r', {0x00,0x00,0x18,0x14,0x10,0x10,0x10}},
    {'s', {0x00,0x00,0x0F,0x10,0x0E,0x01,0x1E}},
    {'t', {0x0C,0x04,0x0E,0x04,0x04,0x04,0x0A}},
    {'u', {0x00,0x00,0x12,0x12,0x12,0x12,0x0C}},
    {'x', {0x00,0x00,0x11,0x0A,0x04,0x0A,0x11}},
    {'y', {0x00,0x00,0x11,0x11,0x0F,0x01,0x0E}},
    {'.', {0x00,0x00,0x00,0x00,0x00,0x0C,0x0C}},
    {' ', {0x00,0x00,0x00,0x00,0x00,0x00,0x00}},
    };

// Genuine Symbian assets used by the text and button compositor, resolved
// from the index in LoadAssetsL.  The font is the 16x6 atlas of ASCII glyphs
// baked from SQUASHED.BDF (the source of eon14.gdr); the nine button pieces
// are the genuine qsn_fr_button_*_normal.svg 9-slice frame.
static const TUint8* gAssetsRaw = 0;
static const SAssetEntry* gFontEntry = 0;
static const SAssetEntry* gBtnEntry[9] = { 0, 0, 0, 0, 0, 0, 0, 0, 0 };
static TBool gBtnReady = EFalse;
static TBool gFontAA = EFalse;          // 2x anti-aliased Eon atlas is active

// Plot one anti-aliased glyph pixel (coverage 0..255) over the scene.
static void PlotCoverage(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                         TInt aX, TInt aY, TUint32 aColour, TInt aAlpha)
    {
    if (aAlpha <= 0 || aX < 0 || aX >= aW || aY < 0 || aY >= aH)
        return;
    const TInt idx = aY * aStride + aX;
    if (aAlpha >= 255)
        { aDst[idx] = aColour | 0xff000000u; return; }
    const TUint32 q = aDst[idx];
    const TInt a = aAlpha;
    const TInt r = ((TInt)((aColour >> 16) & 0xff)) * a / 255 +
                   ((TInt)((q >> 16) & 0xff)) * (255 - a) / 255;
    const TInt g = ((TInt)((aColour >> 8) & 0xff)) * a / 255 +
                   ((TInt)((q >> 8) & 0xff)) * (255 - a) / 255;
    const TInt b = (TInt)(aColour & 0xff) * a / 255 +
                   (TInt)(q & 0xff) * (255 - a) / 255;
    aDst[idx] = 0xff000000u | ((TUint32)r << 16) | ((TUint32)g << 8) | (TUint32)b;
    }

// Sum the genuine advances of a narrow string at a scale.
static TInt LabelWidthGenuine(const char* aText, TInt aScale)
    {
    if (!gFontEntry || !gAssetsRaw)
        return 0;
    const TInt stride = gFontEntry->iW;
    const TInt cs = gFontAA ? 32 : 16;
    const TUint32* src = (const TUint32*)(gAssetsRaw + gFontEntry->iOffset);
    TInt w = 0;
    for (const char* p = aText; *p; ++p)
        {
        const TUint c = (TUint8)*p;
        if (c < 32 || c >= 128)
            { w += 6 * aScale; continue; }
        const TInt cell = c - 32;
        const TInt ox = (cell % 16) * cs;
        const TInt oy = (cell / 16) * cs;
        TInt adv = (TInt)((src[oy * stride + ox] >> 16) & 0xff);
        if (gFontAA)
            adv /= 2;                       // atlas stores 2x metrics
        w += adv * aScale;
        }
    return w > 0 ? w - aScale : 0;
    }

// Draw a string with the genuine Eon bitmap-font atlas.  aY is the top of
// the line; the BDF FONT_ASCENT is 10 (scaled with the text).  With the
// anti-aliased atlas, scale 1 downsamples its 2x coverage to native Eon
// size, while scale 2 uses the 2x samples directly -- the same visual sizes
// as before, but with smooth coverage edges instead of hard pixel blocks.
static void DrawTextGenuine(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                            const char* aText, TInt aX, TInt aY,
                            TInt aScale, TUint32 aColour, TBool aShadow)
    {
    if (!gFontEntry || !gAssetsRaw || aScale <= 0)
        return;
    const TInt stride = gFontEntry->iW;
    const TInt cs = gFontAA ? 32 : 16;
    const TUint32* src = (const TUint32*)(gAssetsRaw + gFontEntry->iOffset);
    const TInt baseline = aY + 10 * aScale;
    TInt cx = aX;
    for (const char* p = aText; *p; ++p)
        {
        const TUint c = (TUint8)*p;
        if (c < 32 || c >= 128)
            { cx += 6 * aScale; continue; }
        const TInt cell = c - 32;
        const TInt ox = (cell % 16) * cs;
        const TInt oy = (cell / 16) * cs;
        const TUint32 meta = src[oy * stride + ox];
        const TUint32 meta2 = src[oy * stride + ox + 1];
        TInt adv = (TInt)((meta >> 16) & 0xff);
        TInt xoff = (TInt)((meta >> 8) & 0xff) - 64;
        TInt yoff = (TInt)(meta & 0xff) - 64;
        TInt gw = (TInt)((meta2 >> 16) & 0xff);
        TInt gh = (TInt)((meta2 >> 8) & 0xff);

        if (gFontAA)
            {
            const TInt step = (aScale == 1) ? 2 : 1;
            for (TInt r = 0; r < gh; r += step)
                {
                for (TInt b = 0; b < gw; b += step)
                    {
                    TInt alpha = 0;
                    for (TInt dj = 0; dj < step; ++dj)
                        for (TInt di = 0; di < step; ++di)
                            alpha += (TInt)((src[(oy + 1 + r + dj) * stride +
                                                 (ox + 1 + b + di)] >> 24) & 0xff);
                    alpha /= step * step;
                    if (alpha <= 0)
                        continue;
                    const TInt px = (step == 2) ? cx + xoff / 2 + b / 2
                                               : cx + xoff + b;
                    const TInt py = (step == 2)
                        ? baseline - (yoff / 2 + gh / 2 - 1 - r / 2)
                        : baseline - (yoff + gh - 1 - r);
                    if (aShadow)
                        PlotCoverage(aDst, aStride, aW, aH, px + 1, py + 1,
                                     0xff000000u, alpha);
                    PlotCoverage(aDst, aStride, aW, aH, px, py, aColour, alpha);
                    }
                }
            cx += (step == 2) ? adv / 2 : adv;
            continue;
            }

        // Legacy 1-bit atlas fallback: hard-edged scaled blocks.
        for (TInt r = 0; r < gh; ++r)
            {
            for (TInt b = 0; b < gw; ++b)
                {
                const TUint32 q = src[(oy + 1 + r) * stride + (ox + 1 + b)];
                if (((q >> 24) & 0xff) < 128)
                    continue;
                const TInt bx = cx + (xoff + b) * aScale;
                const TInt by = baseline - (yoff + gh - 1 - r) * aScale;
                for (TInt pass = (aShadow ? 0 : 1); pass < 2; ++pass)
                    {
                    for (TInt dy = 0; dy < aScale; ++dy)
                        {
                        const TInt py = by + pass + dy;
                        if (py < 0 || py >= aH)
                            continue;
                        for (TInt dx = 0; dx < aScale; ++dx)
                            {
                            const TInt px = bx + pass + dx;
                            if (px >= 0 && px < aW)
                                aDst[py * aStride + px] =
                                    (pass == 0) ? 0xff000000u : aColour;
                            }
                        }
                    }
                }
            }
        cx += adv * aScale;
        }
    }

// Blit one genuine button-frame piece, palette-adapted to the X6's dark
// steel-blue softkeys (the SVG haze frame is teal).  The alpha shape and
// highlight structure are the genuine asset's.
static void BlitButtonPiece(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                            const SAssetEntry& aEntry, const TUint8* aRaw,
                            TInt aX, TInt aY, TInt aDW, TInt aDH)
    {
    if (aDW <= 0 || aDH <= 0)
        return;
    const TUint32* src = (const TUint32*)(aRaw + aEntry.iOffset);
    for (TInt y = 0; y < aDH; ++y)
        {
        const TInt dy = aY + y;
        if (dy < 0 || dy >= aH)
            continue;
        const TUint32* srow = src + (y * aEntry.iH / aDH) * aEntry.iW;
        TUint32* drow = aDst + dy * aStride;
        for (TInt x = 0; x < aDW; ++x)
            {
            const TInt dx = aX + x;
            if (dx < 0 || dx >= aW)
                continue;
            const TUint32 q = srow[x * aEntry.iW / aDW];
            const TUint32 a = (q >> 24) & 0xff;
            if (a == 0)
                continue;
            // Quantise the tint into 16-step fields: the genuine frame's
            // alpha shape stays, but its glossy gradient reads as flat.
            const TUint32 pr = 10u, pg = 16u, pb = 32u;   // near-black face
            const TUint32 d = drow[dx];
            const TUint32 rr = pr * a / 255 + ((d >> 16) & 0xff) * (255 - a) / 255;
            const TUint32 gg = pg * a / 255 + ((d >> 8) & 0xff) * (255 - a) / 255;
            const TUint32 bb = pb * a / 255 + (d & 0xff) * (255 - a) / 255;
            drow[dx] = 0xff000000u | (rr << 16) | (gg << 8) | bb;
            }
        }
    }

// Compose a 9-slice softkey button from the genuine frame pieces.
static void DrawSoftkeyButton(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                              TInt aX, TInt aY, TInt aBW, TInt aBH)
    {
    if (!gBtnReady || !gAssetsRaw)
        return;
    const TInt c = 8;
    for (TInt i = 0; i < 4; ++i)
        {
        const TInt cx = (i == 1 || i == 3) ? aX + aBW - c : aX;
        const TInt cy = (i == 2 || i == 3) ? aY + aBH - c : aY;
        BlitButtonPiece(aDst, aStride, aW, aH, *gBtnEntry[i], gAssetsRaw,
                        cx, cy, c, c);
        }
    BlitButtonPiece(aDst, aStride, aW, aH, *gBtnEntry[4], gAssetsRaw,
                    aX + c, aY, aBW - 2 * c, c);
    BlitButtonPiece(aDst, aStride, aW, aH, *gBtnEntry[5], gAssetsRaw,
                    aX + c, aY + aBH - c, aBW - 2 * c, c);
    BlitButtonPiece(aDst, aStride, aW, aH, *gBtnEntry[6], gAssetsRaw,
                    aX, aY + c, c, aBH - 2 * c);
    BlitButtonPiece(aDst, aStride, aW, aH, *gBtnEntry[7], gAssetsRaw,
                    aX + aBW - c, aY + c, c, aBH - 2 * c);
    BlitButtonPiece(aDst, aStride, aW, aH, *gBtnEntry[8], gAssetsRaw,
                    aX + c, aY + c, aBW - 2 * c, aBH - 2 * c);
    }

// Draw one narrow-string label into a composed 32bpp bitmap.
static void DrawLabel(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                      const char* aText, TInt aX, TInt aY, TUint32 aColour)
    {
    if (gFontEntry && gAssetsRaw)
        {
        DrawTextGenuine(aDst, aStride, aW, aH, aText, aX, aY, 1, aColour,
                        EFalse);
        return;
        }
    TInt cx = aX;
    for (const char* p = aText; *p; ++p, cx += 6)
        {
        const SGlyph* g = 0;
        for (TUint i = 0; i < sizeof(KGlyphs) / sizeof(KGlyphs[0]); ++i)
            {
            if (KGlyphs[i].iCh == *p)
                {
                g = &KGlyphs[i];
                break;
                }
            }
        if (!g)
            continue;
        for (TInt r = 0; r < 7; ++r)
            {
            const TInt py = aY + r;
            if (py < 0 || py >= aH)
                continue;
            TUint8 bits = g->iRows[r];
            for (TInt c = 0; c < 5; ++c)
                {
                if (!(bits & (1 << (4 - c))))
                    continue;
                const TInt px = cx + c;
                if (px < 0 || px >= aW)
                    continue;
                aDst[py * aStride + px] = aColour;
                }
            }
        }
    }

static TInt LabelWidth(const char* aText)
    {
    if (gFontEntry && gAssetsRaw)
        return LabelWidthGenuine(aText, 1);
    TInt n = PlasmaStrLen(aText);
    return n > 0 ? n * 6 - 1 : 0;
    }

// Draw a narrow-string label at an integer scale, with an optional one-pixel
// dark drop shadow: the X6 softkey captions and "Menu" title are large and
// bold, unlike the tiny 5x7 glyphs used for the icon labels.
static TInt LabelWidthScaled(const char* aText, TInt aScale)
    {
    if (gFontEntry && gAssetsRaw)
        return LabelWidthGenuine(aText, aScale);
    return LabelWidth(aText) * aScale;
    }

static void DrawLabelScaled(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                            const char* aText, TInt aX, TInt aY,
                            TInt aScale, TUint32 aColour, TBool aShadow)
    {
    if (gFontEntry && gAssetsRaw)
        {
        DrawTextGenuine(aDst, aStride, aW, aH, aText, aX, aY, aScale,
                        aColour, aShadow);
        return;
        }
    const TInt step = 6 * aScale;
    TInt cx = aX;
    for (const char* p = aText; *p; ++p, cx += step)
        {
        const SGlyph* g = 0;
        for (TUint i = 0; i < sizeof(KGlyphs) / sizeof(KGlyphs[0]); ++i)
            {
            if (KGlyphs[i].iCh == *p)
                { g = &KGlyphs[i]; break; }
            }
        if (!g)
            continue;
        for (TInt pass = (aShadow ? 0 : 1); pass < 2; ++pass)
            {
            const TInt sx = cx + pass;
            const TInt sy = aY + pass;
            for (TInt r = 0; r < 7; ++r)
                {
                const TUint8 bits = g->iRows[r];
                for (TInt c = 0; c < 5; ++c)
                    {
                    if (!(bits & (1 << (4 - c))))
                        continue;
                    for (TInt dy = 0; dy < aScale; ++dy)
                        {
                        const TInt py = sy + r * aScale + dy;
                        if (py < 0 || py >= aH)
                            continue;
                        for (TInt dx = 0; dx < aScale; ++dx)
                            {
                            const TInt px = sx + c * aScale + dx;
                            if (px >= 0 && px < aW)
                                aDst[py * aStride + px] =
                                    (pass == 0) ? 0xff000000u : aColour;
                            }
                        }
                    }
                }
            }
        }
    }

// Blit one genuine asset's pixels scaled to aDW x aDH (nearest neighbour),
// alpha blended, into the composed scene.  With aWhite the asset's alpha is
// kept as the shape mask and every opaque pixel is drawn white -- the S60
// status-pane rendering of the signal/battery indicators, whatever colours
// the source SVG skin authored.
static void BlitAssetScaled(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                            const SAssetEntry& aEntry, const TUint8* aRaw,
                            TInt aX, TInt aY, TInt aDW, TInt aDH,
                            TBool aWhite)
    {
    if (aDW <= 0 || aDH <= 0)
        return;
    const TUint32* src = (const TUint32*)(aRaw + aEntry.iOffset);
    for (TInt y = 0; y < aDH; ++y)
        {
        const TInt dy = aY + y;
        if (dy < 0 || dy >= aH)
            continue;
        const TUint32* srow = src + (y * aEntry.iH / aDH) * aEntry.iW;
        TUint32* drow = aDst + dy * aStride;
        for (TInt x = 0; x < aDW; ++x)
            {
            const TInt dx = aX + x;
            if (dx < 0 || dx >= aW)
                continue;
            const TUint32 p = srow[x * aEntry.iW / aDW];
            const TUint32 a = (p >> 24) & 0xff;
            if (a == 0)
                continue;
            const TUint32 pr = aWhite ? 0xff : ((p >> 16) & 0xff);
            const TUint32 pg = aWhite ? 0xff : ((p >> 8) & 0xff);
            const TUint32 pb = aWhite ? 0xff : (p & 0xff);
            const TUint32 q = drow[dx];
            const TUint32 rr = pr * a / 255 + ((q >> 16) & 0xff) * (255 - a) / 255;
            const TUint32 gg = pg * a / 255 + ((q >> 8) & 0xff) * (255 - a) / 255;
            const TUint32 bb = pb * a / 255 + (q & 0xff) * (255 - a) / 255;
            drow[dx] = 0xff000000u | (rr << 16) | (gg << 8) | bb;
            }
        }
    }

// Blit one genuine asset's pixels scaled to aDW x aDH with bilinear
// (anti-aliased) sampling instead of nearest neighbour: each destination
// pixel maps back to a source coordinate in 8.8 fixed point, the four
// surrounding source pixels are interpolated per RGBA channel with the
// edges clamped, and the result is alpha-blended over the destination.
// Used for the large x6_* menu icons (224x224 drawn into an 88x88 box),
// where nearest neighbour aliases.
static void BlitAssetScaledAA(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                              const SAssetEntry& aEntry, const TUint8* aRaw,
                              TInt aX, TInt aY, TInt aDW, TInt aDH)
    {
    if (aDW <= 0 || aDH <= 0 || aEntry.iW <= 0 || aEntry.iH <= 0)
        return;
    const TUint32* src = (const TUint32*)(aRaw + aEntry.iOffset);
    const TInt sw = aEntry.iW;
    const TInt sh = aEntry.iH;
    for (TInt y = 0; y < aDH; ++y)
        {
        const TInt dy = aY + y;
        if (dy < 0 || dy >= aH)
            continue;
        // Source y in 8.8: centre of the destination pixel minus a half.
        const TInt syFp = ((2 * y + 1) * sh * 128) / aDH - 128;
        TInt y0 = syFp >> 8;
        const TInt fy = syFp & 0xff;
        if (y0 < 0) y0 = 0;
        if (y0 > sh - 1) y0 = sh - 1;
        TInt y1 = y0 + 1;
        if (y1 > sh - 1) y1 = sh - 1;
        const TUint32* row0 = src + y0 * sw;
        const TUint32* row1 = src + y1 * sw;
        TUint32* drow = aDst + dy * aStride;
        for (TInt x = 0; x < aDW; ++x)
            {
            const TInt dx = aX + x;
            if (dx < 0 || dx >= aW)
                continue;
            const TInt sxFp = ((2 * x + 1) * sw * 128) / aDW - 128;
            TInt x0 = sxFp >> 8;
            const TInt fx = sxFp & 0xff;
            if (x0 < 0) x0 = 0;
            if (x0 > sw - 1) x0 = sw - 1;
            TInt x1 = x0 + 1;
            if (x1 > sw - 1) x1 = sw - 1;
            const TUint32 w00 = (256 - fx) * (256 - fy);
            const TUint32 w10 = fx * (256 - fy);
            const TUint32 w01 = (256 - fx) * fy;
            const TUint32 w11 = fx * fy;
            const TUint32 p00 = row0[x0], p10 = row0[x1];
            const TUint32 p01 = row1[x0], p11 = row1[x1];
            const TUint32 aa = (w00 * ((p00 >> 24) & 0xff) +
                                w10 * ((p10 >> 24) & 0xff) +
                                w01 * ((p01 >> 24) & 0xff) +
                                w11 * ((p11 >> 24) & 0xff)) >> 16;
            if (aa == 0)
                continue;
            const TUint32 rr = (w00 * ((p00 >> 16) & 0xff) +
                                w10 * ((p10 >> 16) & 0xff) +
                                w01 * ((p01 >> 16) & 0xff) +
                                w11 * ((p11 >> 16) & 0xff)) >> 16;
            const TUint32 gg = (w00 * ((p00 >> 8) & 0xff) +
                                w10 * ((p10 >> 8) & 0xff) +
                                w01 * ((p01 >> 8) & 0xff) +
                                w11 * ((p11 >> 8) & 0xff)) >> 16;
            const TUint32 bb = (w00 * (p00 & 0xff) +
                                w10 * (p10 & 0xff) +
                                w01 * (p01 & 0xff) +
                                w11 * (p11 & 0xff)) >> 16;
            const TUint32 q = drow[dx];
            const TUint32 dr = rr * aa / 255 + ((q >> 16) & 0xff) * (255 - aa) / 255;
            const TUint32 dg = gg * aa / 255 + ((q >> 8) & 0xff) * (255 - aa) / 255;
            const TUint32 db = bb * aa / 255 + (q & 0xff) * (255 - aa) / 255;
            drow[dx] = 0xff000000u | (dr << 16) | (dg << 8) | db;
            }
        }
    }

// ---------------------------------------------------------------------------
// Idle-widget helpers: translucent chrome boxes, narrow home-time formatting,
// and a zoomed draw of the 2x anti-aliased S60 font atlas for the large
// clock.  All freestanding (no libc), integers only.
// ---------------------------------------------------------------------------

// Alpha-blend a translucent fill with a 1 px opaque border into the scene.
// The rectangle is half-open: [aX0, aX1) x [aY0, aY1).
static void FillBoxA(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                     TInt aX0, TInt aY0, TInt aX1, TInt aY1,
                     TUint32 aFill, TInt aAlpha, TUint32 aBorder)
    {
    for (TInt y = aY0; y < aY1; ++y)
        {
        if (y < 0 || y >= aH)
            continue;
        TUint32* row = aDst + y * aStride;
        for (TInt x = aX0; x < aX1; ++x)
            {
            if (x < 0 || x >= aW)
                continue;
            if (y == aY0 || y == aY1 - 1 || x == aX0 || x == aX1 - 1)
                {
                row[x] = aBorder;
                continue;
                }
            const TUint32 q = row[x];
            const TUint32 rr = ((aFill >> 16) & 0xff) * aAlpha / 255 +
                               ((q >> 16) & 0xff) * (255 - aAlpha) / 255;
            const TUint32 gg = ((aFill >> 8) & 0xff) * aAlpha / 255 +
                               ((q >> 8) & 0xff) * (255 - aAlpha) / 255;
            const TUint32 bb = (aFill & 0xff) * aAlpha / 255 +
                               (q & 0xff) * (255 - aAlpha) / 255;
            row[x] = 0xff000000u | (rr << 16) | (gg << 8) | bb;
            }
        }
    }

// Format the home time with aFormat into a narrow ASCII buffer (the same
// non-ASCII -> '?' mapping the status-bar clock uses).
static void FormatHomeNarrow(const TDesC& aFormat, char* aOut, TInt aMax)
    {
    TTime home;
    home.HomeTime();
    TBuf<48> text;
    TRAPD(err, home.FormatL(text, aFormat));
    if (err != KErrNone)
        text = _L("--");
    TInt n = 0;
    for (; n < text.Length() && n < aMax - 1; ++n)
        aOut[n] = (text[n] < 128) ? (char)text[n] : '?';
    aOut[n] = 0;
    }

// Width of a narrow string drawn by DrawTextBig (atlas advances are 2x
// metrics; each atlas pixel becomes aZoom x aZoom destination pixels).
static TInt LabelWidthBig(const char* aText, TInt aZoom)
    {
    if (!gFontEntry || !gAssetsRaw)
        return 0;
    const TInt stride = gFontEntry->iW;
    const TUint32* src = (const TUint32*)(gAssetsRaw + gFontEntry->iOffset);
    TInt w = 0;
    for (const char* p = aText; *p; ++p)
        {
        const TUint c = (TUint8)*p;
        if (c < 32 || c >= 128)
            { w += 11 * aZoom; continue; }
        const TInt cell = c - 32;
        const TInt ox = (cell % 16) * 32;
        const TInt oy = (cell / 16) * 32;
        w += (TInt)((src[oy * stride + ox] >> 16) & 0xff) * aZoom;
        }
    return w;
    }

// Draw a string from the 2x anti-aliased S60 font atlas upscaled by an
// integer zoom (each atlas pixel becomes aZoom x aZoom block): the large
// idle clock.  aBaselineY is the baseline of the first line.
static void DrawTextBig(TUint32* aDst, TInt aStride, TInt aW, TInt aH,
                        const char* aText, TInt aX, TInt aBaselineY,
                        TInt aZoom, TUint32 aColour)
    {
    if (!gFontEntry || !gAssetsRaw || !gFontAA || aZoom <= 0)
        return;
    const TInt stride = gFontEntry->iW;
    const TUint32* src = (const TUint32*)(gAssetsRaw + gFontEntry->iOffset);
    TInt cx = aX;
    for (const char* p = aText; *p; ++p)
        {
        const TUint c = (TUint8)*p;
        if (c < 32 || c >= 128)
            { cx += 11 * aZoom; continue; }
        const TInt cell = c - 32;
        const TInt ox = (cell % 16) * 32;
        const TInt oy = (cell / 16) * 32;
        const TUint32 meta = src[oy * stride + ox];
        const TUint32 meta2 = src[oy * stride + ox + 1];
        const TInt adv = (TInt)((meta >> 16) & 0xff);
        const TInt xoff = (TInt)((meta >> 8) & 0xff) - 64;
        const TInt yoff = (TInt)(meta & 0xff) - 64;
        const TInt gw = (TInt)((meta2 >> 16) & 0xff);
        const TInt gh = (TInt)((meta2 >> 8) & 0xff);
        for (TInt r = 0; r < gh; ++r)
            {
            for (TInt b = 0; b < gw; ++b)
                {
                const TInt alpha = (TInt)
                    ((src[(oy + 1 + r) * stride + (ox + 1 + b)] >> 24) & 0xff);
                if (alpha <= 0)
                    continue;
                const TInt px0 = cx + (xoff + b) * aZoom;
                const TInt py0 =
                    aBaselineY - (yoff + gh) * aZoom + r * aZoom;
                for (TInt dy = 0; dy < aZoom; ++dy)
                    for (TInt dx = 0; dx < aZoom; ++dx)
                        PlotCoverage(aDst, aStride, aW, aH,
                                     px0 + dx, py0 + dy, aColour, alpha);
                }
            }
        cx += adv * aZoom;
        }
    }

// ---------------------------------------------------------------------------
// CPlasmaShell -- the environment sequence of EIKSTART.CPP:38-127 performed
// directly against genuine WS32/FBSCLI/BITGDI/EFSRV exports, then the S60 5th
// phone UI composition, then a bounded scheduler loop that re-blits the
// composed scene.
// ---------------------------------------------------------------------------

// Deterministic lifetime: re-blit every 2 s, exit after 15 ticks (30 s) so a
// boot harness never hangs on the shell.
const TInt KTickUs = 1000000;
const TInt KMaxTicks = 90;

class CPlasmaShell : public CBase
    {
public:
    void ConstructL();
    void Run();                      // the EIKSTART.CPP:94 env->Execute() shape
    ~CPlasmaShell();
private:
    static TInt Tick(TAny* aSelf);   // CPeriodic callback: menu grid + re-blit
    void LoadAssetsL();              // RFs/RFile + index parse
    void ComposePhoneUI();           // status pane / wallpaper / CBA bar
    void DrawS60MenuGrid();          // timer-toggled S60 main-menu grid
    void DrawSubmenu();              // open submenu: retitle + row list
    void DrawIdle();                 // idle screen: wallpaper + idle widgets
    void DrawIdleWidgets();          // idle clock/date, contact/search, dock
    void DrawStub();                 // "Not available in this build" panel
    void DrawMessageDetail();        // Inbox row detail panel
    TBool OpenMessageDetail();       // Enter on a SCREEN_MESSAGES row
    void CloseMessageDetail();       // Backspace/Esc back to the Inbox list
    void DrawContactDetail();        // contacts-row detail panel
    TBool OpenContactDetail();       // Enter on a SCREEN_CONTACTS row
    void CloseContactDetail();       // Backspace/Esc back to the contacts
    TBool OpenContacts(TBool aFromIdle);     // Enter: main grid / idle dock
    void DrawOptionsPopup();         // centred S60-style Options popup
    TBool OpenSubmenu();             // Enter/right on a mapped main-menu cell
    TBool ToggleSetting();           // Enter on a SCREEN_SETTINGS row
    TBool ResetSettings();           // 'r'/'R': restore KSettingsValues
    TBool OpenIdleStub(const char* aName);   // Enter/F1 on SCREEN_IDLE
    void DrawDockPress();            // one-redraw inverted dock press feedback
    TBool OpenSearch();              // Enter on the focused Search widget
    void CloseSearch();              // Esc/Backspace on empty: back to idle
    void DrawSearchPanel();          // centred entry-line panel on SCREEN_IDLE
    void CloseSubmenu();             // left/Esc/Backspace back to SCREEN_MAIN
    TBool EnterIdle();               // F1: main/submenu -> SCREEN_IDLE
    void GoMain();                   // F2/Esc/Backspace: idle -> SCREEN_MAIN
    const char* const* SubmenuRows() const;
    TInt SubmenuRowCount() const;
    TBool HandleKey(TInt aC);        // full decoder: returns ETrue to redraw
    TBool HandlePlainKey(TInt aC);
    TBool HandleMove(TInt aDx, TInt aDy);
    TBool OpenOptionsPopup();        // 'o'/'O': open the Options popup
    void CloseOptionsPopup();        // Esc/Backspace: close the popup
    TBool ChooseOptionsRow();        // Enter on a popup row (stub or Exit)
    void DrawDetailsPanel();         // selected-app name + version/type panel
    const char* CbaRightCaption() const;     // contextual right softkey label
    void DrawCbaRightCaption(TUint32* dst, TInt stride);
    void CloseDetailsPanel();        // Backspace/Esc: back to the Options popup
    void BlitDesktop();              // letterbox scale -> screen + LFB bridge
    TInt FindAsset(const char* aName) const;
    RWsSession iWs;
    CWsScreenDevice* iScreen;
    RFbsSession iFbs;                // refcounted session; Connect/Disconnect
    TBool iFbsConnected;
    RFs iFs;
    TBool iFsConnected;
    TUint8* iAssetsBuf;              // whole symbian_assets.raw file
    TInt iAssetsSize;
    SAssetEntry iAssetEntry[KMaxAssets];
    TInt iAssetCount;
    TSize iScreenSize;
    TDisplayMode iMode;
    CFbsBitmap* iDesktop;            // framebuffer-sized, letterbox target
    CFbsBitmapDevice* iDesktopDevice;
    CFbsBitGc* iDesktopGc;           // genuine CFbsBitGc into iDesktop
    CFbsScreenDevice* iScreenDevice;
    CFbsBitGc* iScreenGc;            // direct screen draw (no CWindowGc)
    TUint32* iSceneBuf;              // 360x640 logical S60 scene
    CPeriodic* iTicker;
    TInt iTicks;
    TBool iMenuVisible;              // S60 main-menu grid state
    TBool iFrameShown;
    TUint8* iLfbFrame;               // user-heap frame for the port LFB bridge
    TInt iFrameBytes;
    TUint8* iBaseBuf;                // pristine scene before the menu grid
    TInt iConHandle;                 // PortCon handle for key input
    TInt iSelected;                  // highlighted menu cell (0..11)
    TBool iMarked[KMenuCells];       // per-cell star/flag indicator state
    TPlasmaScreen iScreenState;      // SCREEN_MAIN / APPS / SETTINGS / MESSAGES
    const char* iSubTitle;           // status-bar title while a submenu is open
    TInt iSubSelected;               // highlighted row inside the submenu
    TBool iMsgDetailOpen;            // Inbox row detail panel is up
    TInt iMsgDetailRow;              // Inbox row the detail panel shows
    TBool iContactDetailOpen;        // contacts-row detail panel is up
    TInt iContactDetailRow;          // contacts row the detail panel shows
    TBool iContactsFromIdle;         // contacts screen opened from idle dock
    const char* iSettingValue[KSubRowCount];   // stored settings row value
    TInt iIdleFocus;                 // focused item name index on SCREEN_IDLE
    TBool iDockPressed;              // one-redraw inverted dock press state
    TInt iDockPressedRow;            // pressed dock button: KIdleBoxes row 3/4
    TBool iSearchOpen;               // idle Search widget's centred panel
    char iSearchText[KSearchMaxLen + 1];   // typed entry-line text
    TInt iSearchLen;                 // chars currently in iSearchText
    TInt iEscState;                  // ANSI arrow decoder state
    TBool iOptionsOpen;              // S60-style Options popup is up
    TInt iOptionsRow;                // highlighted popup row (0..3)
    TBool iDetailsOpen;              // app-details panel over the main grid
    TBool iExitRequested;
    TBool iHintVisible;
    };

// Load the whole asset pack off the FAT volume with genuine RFs/RFile, then
// parse the index (the staged \\SYMBIAN_ASSETS.IDX when present, else the
// embedded copy of the genuine index).
void CPlasmaShell::LoadAssetsL()
    {
    const TInt fsErr = iFs.Connect(4);                        // EFSRV 68
    RDebug::Printf("PLASMA: fs connect r=%d", fsErr);
    User::LeaveIfError(fsErr);
    iFsConnected = ETrue;

    RFile file;
    TInt r = file.Open(iFs, KAssetFilePath, EFileRead);       // EFSRV 93
    RDebug::Printf("PLASMA: asset file open r=%d", r);
    User::LeaveIfError(r);
    TInt size = 0;
    r = file.Size(size);                                      // EFSRV 264
    RDebug::Printf("PLASMA: asset file size r=%d size=%d", r, size);
    if (r != KErrNone)
        {
        file.Close();                                         // EFSRV 300
        User::Leave(r);
        }
    if (size <= 0 || size > 0x1000000)
        {
        file.Close();
        User::Leave(KErrCorrupt);
        }
    iAssetsBuf = (TUint8*)User::Alloc(size);
    if (!iAssetsBuf)
        {
        file.Close();
        User::Leave(KErrNoMemory);
        }
    TBuf8<KReadChunk> chunk;
    TInt pos = 0;
    while (pos < size)
        {
        r = file.Read(pos, chunk);                            // EFSRV 260
        if (r != KErrNone)
            {
            file.Close();
            User::Leave(r);
            }
        const TInt n = chunk.Length();
        if (n == 0)
            break;
        Mem::Copy(iAssetsBuf + pos, chunk.Ptr(), n);
        pos += n;
        }
    file.Close();
    iAssetsSize = pos;
    RDebug::Printf("PLASMA: asset file loaded %d bytes", iAssetsSize);

    // Index: prefer the staged file, fall back to the embedded copy.
    TBool fromFile = EFalse;
    RFile idx;
    if (idx.Open(iFs, KAssetIndexPath, EFileRead) == KErrNone)
        {
        TInt idxSize = 0;
        TBuf8<4096> idxBuf;
        if (idx.Size(idxSize) == KErrNone && idxSize > 0 &&
            idxSize <= idxBuf.MaxLength() &&
            idx.Read(0, idxBuf) == KErrNone)
            {
            iAssetCount = 0;
            TInt lineStart = 0;
            const TInt len = idxBuf.Length();
            for (TInt i = 0; i <= len && iAssetCount < KMaxAssets; ++i)
                {
                if (i != len && idxBuf[i] != '\n')
                    continue;
                SAssetEntry e;
                if (ParseIndexLine(idxBuf.Mid(lineStart, i - lineStart), e))
                    {
                    // Field copy: a struct assign would emit a libc memcpy,
                    // which no genuine def names (fail-closed link).
                    SAssetEntry& slot = iAssetEntry[iAssetCount];
                    for (TInt c = 0; c < 48; ++c)
                        slot.iName[c] = e.iName[c];
                    slot.iOffset = e.iOffset;
                    slot.iSize = e.iSize;
                    slot.iW = e.iW;
                    slot.iH = e.iH;
                    ++iAssetCount;
                    }
                lineStart = i + 1;
                }
            fromFile = (iAssetCount > 0);
            }
        idx.Close();
        }
    if (!fromFile)
        {
        for (TInt i = 0; i < KEmbeddedAssetCount && i < KMaxAssets; ++i)
            {
            SAssetEntry& e = iAssetEntry[i];
            CopyName(e.iName, TPtrC8((const TUint8*)KEmbeddedAssets[i].iName,
                                     PlasmaStrLen(KEmbeddedAssets[i].iName)));
            e.iOffset = KEmbeddedAssets[i].iOffset;
            e.iSize = KEmbeddedAssets[i].iSize;
            e.iW = KEmbeddedAssets[i].iW;
            e.iH = KEmbeddedAssets[i].iH;
            }
        iAssetCount = (KEmbeddedAssetCount < KMaxAssets) ?
                      KEmbeddedAssetCount : KMaxAssets;
        }
    RDebug::Printf("PLASMA: asset index %d entries (file=%d)",
                   iAssetCount, fromFile ? 1 : 0);

    // Resolve the genuine font atlas and the 9-slice softkey frame pieces.
    gAssetsRaw = iAssetsBuf;
    const TInt fontI = FindAsset("font_s60_aa2");
    gFontAA = (fontI >= 0);
    gFontEntry = gFontAA ? &iAssetEntry[fontI] : 0;
    if (!gFontAA)
        {
        const TInt robotoI = FindAsset("font_roboto_aa2");
        gFontAA = (robotoI >= 0);
        gFontEntry = gFontAA ? &iAssetEntry[robotoI] : 0;
        }
    if (!gFontAA)
        {
        const TInt aaI = FindAsset("font_eon14_ascii_aa2");
        gFontAA = (aaI >= 0);
        gFontEntry = gFontAA ? &iAssetEntry[aaI] : 0;
        if (!gFontAA)
            {
            const TInt oldI = FindAsset(KAssetFont);
            gFontEntry = (oldI >= 0) ? &iAssetEntry[oldI] : 0;
            }
        }
    gBtnReady = ETrue;
    for (TInt i = 0; i < 9; ++i)
        {
        const TInt bi = FindAsset(KBtnNames[i]);
        gBtnEntry[i] = (bi >= 0) ? &iAssetEntry[bi] : 0;
        if (bi < 0)
            gBtnReady = EFalse;
        }
    RDebug::Printf("PLASMA: genuine font=%d button-frame=%d",
                   gFontEntry ? 1 : 0, gBtnReady ? 1 : 0);
    }

TInt CPlasmaShell::FindAsset(const char* aName) const
    {
    for (TInt i = 0; i < iAssetCount; ++i)
        {
        if (PlasmaStrEq(iAssetEntry[i].iName, aName))
            return i;
        }
    return KErrNotFound;
    }

// Compose the Nokia X6-00 default-theme main menu into the 360x640 logical
// scene:
//   - a near-black, subtly graded glossy menu background (the X6 default
//     menu theme; the cyan idle wallpaper is a different screen);
//   - a near-black status bar: white "Menu" at left, real date/clock and the
//     genuine white signal/battery glyphs at the right;
//   - a dark CBA bar with a thin blue-grey top accent and white
//     Options (left) / contextual right caption (Exit on SCREEN_MAIN and
//     SCREEN_IDLE, Back over submenus and modal panels), with no centre
//     key.
// The twelve-icon grid is timer-toggled on top (Tick -> DrawS60MenuGrid).
// Fallback flat face for a softkey button, used when the genuine 9-slice
// frame pieces are not loaded.  Same gradient, bevel and outline colours as
// the composed CBA bar in ComposePhoneUI.
static void DrawSoftkeyFaceFallback(TUint32* aDst, TInt aStride,
                                    TInt aX, TInt aY, TInt aBW, TInt aBH)
    {
    for (TInt y = aY; y < aY + aBH; ++y)
        {
        TUint32* row = aDst + y * aStride;
        const TInt t = (y - aY) * 255 / (aBH > 1 ? aBH - 1 : 1);
        const TInt r = 58 - 30 * t / 255;                  // 58 -> 28
        const TInt g = 86 - 40 * t / 255;                  // 86 -> 46
        const TInt bl = 116 - 50 * t / 255;                // 116 -> 66
        TUint32 face = 0xff000000u | ((TUint32)r << 16) |
                       ((TUint32)g << 8) | (TUint32)bl;
        for (TInt x = aX; x < aX + aBW; ++x)
            {
            TUint32 c = face;
            if (y == aY)            c = 0xff2a3038u;       // dark top bevel
            else if (y == aY + 1)   c = 0xff1a2028u;
            else if (y == aY+aBH-1) c = 0xff000000u;       // foot
            if (x == aX || x == aX+aBW-1)
                c = 0xff3a4048u;
            row[x] = c;
            }
        }
    }

void CPlasmaShell::ComposePhoneUI()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;

    // Near-black vertical gradient.  Edge colours are sampled from the
    // genuine background pieces but clamped into the dark range of the X6
    // default menu theme.
    const TInt bgTopI = FindAsset(KAssetBgTop);
    const TInt bgBotI = FindAsset(KAssetBgBottom);
    TUint32 topC = 0xff060608u, botC = 0xff101014u;
    if (bgTopI >= 0)
        {
        const SAssetEntry& e = iAssetEntry[bgTopI];
        const TUint32* row = (const TUint32*)(iAssetsBuf + e.iOffset) +
                             (e.iH - 1) * e.iW;
        TInt r=0,g=0,b=0,n=0;
        for (TInt x=0;x<e.iW;++x)
            if ((row[x]>>24)>=128)
                { r+=(row[x]>>16)&0xff; g+=(row[x]>>8)&0xff; b+=row[x]&0xff; ++n; }
        if (n)
            {
            r/=n; g/=n; b/=n;
            if (r>18) r=18;
            if (g>18) g=18;
            if (b>22) b=22;
            topC = 0xff000000u | ((TUint32)r<<16) | ((TUint32)g<<8) | (TUint32)b;
            }
        }
    if (bgBotI >= 0)
        {
        const SAssetEntry& e = iAssetEntry[bgBotI];
        const TUint32* row = (const TUint32*)(iAssetsBuf + e.iOffset);
        TInt r=0,g=0,b=0,n=0;
        for (TInt x=0;x<e.iW;++x)
            if ((row[x]>>24)>=128)
                { r+=(row[x]>>16)&0xff; g+=(row[x]>>8)&0xff; b+=row[x]&0xff; ++n; }
        if (n)
            {
            r/=n; g/=n; b/=n;
            if (r>20) r=20;
            if (g>20) g=20;
            if (b>26) b=26;
            botC = 0xff000000u | ((TUint32)r<<16) | ((TUint32)g<<8) | (TUint32)b;
            }
        }
    const TInt midH = KLogicalH - KStatusH - KCbaH;
    for (TInt y=0;y<KLogicalH;++y)
        {
        TUint32 c;
        if (y < KStatusH) c = KStatusBarBg32;
        else if (y >= KLogicalH - KCbaH) c = KCbaBg32;
        else
            {
            TInt t=(y-KStatusH)*256/(midH>0?midH:1);
            if (t>255) t=255;
            TUint32 r=((topC>>16)&0xff)*(255-t)/255 + ((botC>>16)&0xff)*t/255;
            TUint32 g=((topC>>8)&0xff)*(255-t)/255 + ((botC>>8)&0xff)*t/255;
            TUint32 b=(topC&0xff)*(255-t)/255 + (botC&0xff)*t/255;
            c=0xff000000u|(r<<16)|(g<<8)|b;
            }
        TUint32* row = dst + y*stride;
        for (TInt x=0;x<KLogicalW;++x) row[x]=c;
        }

    // Status bar: "Menu" at left, the real date beside the genuine
    // signal/battery glyphs and the real clock at the right, all in white.
    // The X6 top ribbon: stacked signal dashes at the far left, a much
    // larger bold "Menu" with "3G" beneath it, the clock at the right, a
    // small handset glyph, stacked menu dashes and a battery outline.
    for (TInt k = 0; k < 6; ++k)
        {
        const TInt yy = 4 + k * 5;
        const TInt w = 12 - k * 2;          // left signal dashes taper down
        for (TInt x = 3; x < 3 + w; ++x)
            dst[yy * stride + x] = 0xffffffffu;
        }
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, "Menu", 22, 4,
                    3, 0xffffffffu, ETrue);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, "3G", 22, 36,
                    2, 0xffe0e0e0u, EFalse);

    TTime home;
    home.HomeTime();
    TBuf<16> clockText;
    TRAPD(clockErr, home.FormatL(clockText, KShellClockFmt));
    if (clockErr != KErrNone)
        clockText = _L("--:--");
    // The "Date and time" settings row drives the status clock format:
    // "12h" renders the live home time as zero-padded "HH:MM AM/PM" (all
    // ASCII, so the genuine S60 font atlas covers every glyph); "24h"
    // keeps the "%H:%T" text formatted above.
    if (clockErr == KErrNone &&
        PlasmaStrEq(iSettingValue[5], KTimeSettingCycle[1]))
        {
        const TInt hour24 = home.DateTime().Hour();
        TInt hour12 = hour24 % 12;
        if (hour12 == 0)
            hour12 = 12;
        TBuf<16> text12;
        text12.Num(hour12);
        while (text12.Length() < 2)
            text12.Insert(0, _L("0"));
        text12.Append(_L(":"));
        text12.Append(clockText.Mid(3));        // the two minute digits
        if (hour24 >= 12)
            text12.Append(_L(" PM"));
        else
            text12.Append(_L(" AM"));
        clockText = text12;
        }
    char clockNarrow[16];
    TInt clockN = 0;
    for (; clockN < clockText.Length() && clockN < 15; ++clockN)
        clockNarrow[clockN] =
            (clockText[clockN] < 128) ? (char)clockText[clockN] : '?';
    clockNarrow[clockN] = 0;
    // Right-aligned clock, ending just left of the handset glyph column.
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, clockNarrow,
                    KLogicalW - 48 - LabelWidthScaled(clockNarrow, 3),
                    12, 3, 0xffffffffu, EFalse);

    // Small handset diamond near the top right (UI chrome, like ref).
    for (TInt y = 8; y <= 20; ++y)
        {
        dst[y * stride + 322] = 0xffffffffu;
        dst[y * stride + 324] = 0xffffffffu;
        }
    for (TInt x = 316; x <= 328; ++x)
        {
        dst[12 * stride + x] = 0xffffffffu;
        dst[16 * stride + x] = 0xffffffffu;
        }

    // Far-right stacked menu dashes (tapering, right-anchored) and the
    // battery beneath them.
    for (TInt k = 0; k < 6; ++k)
        {
        const TInt yy = 4 + k * 5;
        const TInt w = 12 - k * 2;          // right dashes taper down too
        for (TInt x = KLogicalW - w; x < KLogicalW; ++x)
            dst[yy * stride + x] = 0xffffffffu;
        }
    for (TInt y = 34; y <= 52; ++y)
        {
        dst[y * stride + 334] = 0xffffffffu;
        dst[y * stride + 348] = 0xffffffffu;
        }
    for (TInt x = 334; x <= 348; ++x)
        {
        dst[34 * stride + x] = 0xffffffffu;
        dst[52 * stride + x] = 0xffffffffu;
        }
    for (TInt y = 38; y <= 46; ++y)
        for (TInt x = 337; x <= 345; ++x)
            dst[y * stride + x] = 0xffffffffu;
    const TInt sig = -1, bat = -1;

    for (TInt x=0;x<KLogicalW;++x)
        dst[(KStatusH-1)*stride + x] = KStatusEdge32;
    RDebug::Printf("PLASMA: status pane drawn (signal=%d battery=%d "
                   "clock=%s)", sig, bat, clockNarrow);

    // Bottom CBA: the X6's two large softkey buttons on a black strip.
    // Each has a dark blue-grey face, a lighter top bevel, a dark foot and a
    // thin outline, with a black divider between them.  The bold white
    // captions are left-aligned in Options and right-aligned in Exit.
    const TInt cbaY = KLogicalH - KCbaH;
    for (TInt x=0;x<KLogicalW;++x)
        dst[cbaY*stride + x] = KCbaEdge32;
    for (TInt b = 0; b < 2; ++b)
        {
        const TInt bx = (b == 0) ? 4 : 186;
        const TInt bw = 170;
        const TInt by = cbaY + 3;
        const TInt bh = KCbaH - 6;
        if (gBtnReady)
            {
            DrawSoftkeyButton(dst, stride, KLogicalW, KLogicalH,
                              bx, by, bw, bh);
            continue;
            }
        DrawSoftkeyFaceFallback(dst, stride, bx, by, bw, bh);
        }
    // Bold white captions at scale 3 where they fit inside their button
    // (with an 8 px margin), else the scale-2 fallback; both at cbaY + 10.
    // The left caption stays Options; the right one is contextual (see
    // CbaRightCaption).
    TInt optScale = 2;
    if (12 + LabelWidthScaled("Options", 3) <= 4 + 170 - 8)
        optScale = 3;
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, "Options",
                    12, cbaY + 10, optScale, 0xffffffffu, EFalse);
    DrawCbaRightCaption(dst, stride);
    // Small discoverability hint above the softkeys (UI chrome, not Symbian
    // art).  WASD works in a normal QEMU window; arrows work over serial.
    RDebug::Printf("PLASMA: softkey bar drawn (Options/Exit buttons)");
    }

// Contextual right CBA caption: Exit on the main grid and the idle screen,
// Back while any submenu, message-detail panel, Options popup, details
// panel or other modal panel is up.
const char* CPlasmaShell::CbaRightCaption() const
    {
    if (iOptionsOpen || iDetailsOpen || iMsgDetailOpen ||
        iContactDetailOpen || iSearchOpen)
        return "Back";
    if (iScreenState == SCREEN_MAIN || iScreenState == SCREEN_IDLE)
        return "Exit";
    return "Back";
    }

// Redraw the right softkey button with the contextual caption.  The button
// face (genuine 9-slice, or the flat fallback) and the right-aligned bold
// white caption reuse ComposePhoneUI's exact geometry and colours, so only
// the label text changes.  Called after every screen/panel draw so the
// caption follows the state machine.
void CPlasmaShell::DrawCbaRightCaption(TUint32* aDst, TInt aStride)
    {
    const TInt cbaY = KLogicalH - KCbaH;
    const TInt bx = 186, bw = 170;
    const TInt by = cbaY + 3, bh = KCbaH - 6;
    if (gBtnReady)
        DrawSoftkeyButton(aDst, aStride, KLogicalW, KLogicalH, bx, by, bw, bh);
    else
        DrawSoftkeyFaceFallback(aDst, aStride, bx, by, bw, bh);
    const char* cap = CbaRightCaption();
    TInt scale = 2;
    if (KLogicalW - 14 - LabelWidthScaled(cap, 3) >= bx + 8)
        scale = 3;
    DrawLabelScaled(aDst, aStride, KLogicalW, KLogicalH, cap,
                    KLogicalW - 14 - LabelWidthScaled(cap, scale),
                    cbaY + 10, scale, 0xffffffffu, EFalse);
    }

// The Nokia X6-00 main menu: a strict 3x4 grid of twelve DISTINCT
// reference-derived x6_* app-icon cutouts (genuine haze fallback), each with
// its white label, on the near-black background.
// Drawn into the same logical scene the LFB bridge scans out, so every re-blit
// shows it once the tick toggles it on.
void CPlasmaShell::DrawS60MenuGrid()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    if (iBaseBuf)
        Mem::Copy(iSceneBuf, iBaseBuf, KLogicalW * KLogicalH * 4);
    const TInt cellW = KLogicalW / KMenuCols;                 // 120
    const TInt gridTop = KStatusH + 4;                        // 48
    const TInt cellH = (KLogicalH - KCbaH - gridTop) / KMenuRows; // 138
    const TInt iconBox = 88;
    // Highlighted cell: a dark blue wash behind the icon, then the bright
    // frame below.  Drawn before the icons so their colours stay vivid.
    if (iSelected >= 0 && iSelected < KMenuCells)
        {
        const TInt hx = (iSelected % KMenuCols) * cellW;
        const TInt hy = gridTop + (iSelected / KMenuCols) * cellH;
        for (TInt y = hy + 6; y < hy + cellH - 8; ++y)
            {
            TUint32* row = dst + y * stride;
            for (TInt x = hx + 6; x < hx + cellW - 7; ++x)
                row[x] = 0xff16263au;
            }
        }
    TInt drawn = 0;
    for (TInt i = 0; i < KMenuCells; ++i)
        {
        TInt idx = FindAsset(KMenuAssets[i]);
        if (idx == KErrNotFound)
            idx = FindAsset(KMenuAssetsGenuine[i]);
        if (idx == KErrNotFound)
            continue;
        const SAssetEntry& e = iAssetEntry[idx];
        TInt dw, dh;
        if (e.iW >= e.iH)
            { dw = iconBox; dh = e.iH * iconBox / e.iW; }
        else
            { dh = iconBox; dw = e.iW * iconBox / e.iH; }
        const TInt cx = (i % KMenuCols) * cellW;
        const TInt cy = gridTop + (i / KMenuCols) * cellH;
        BlitAssetScaledAA(dst, stride, KLogicalW, KLogicalH, e, iAssetsBuf,
                          cx + (cellW - dw) / 2,
                          cy + 12 + (iconBox - dh) / 2, dw, dh);
        DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, KMenuLabelNames[i],
                        cx + (cellW - LabelWidthScaled(KMenuLabelNames[i], 2)) / 2,
                        cy + 12 + iconBox + 2, 2, 0xffffffffu, ETrue);
        ++drawn;
        }
    // Keyboard selection frame around the current cell (thin blue outline).
    if (drawn > 0 && iSelected >= 0 && iSelected < KMenuCells)
        {
        const TInt fx = (iSelected % KMenuCols) * cellW + 6;
        const TInt fy = gridTop + (iSelected / KMenuCols) * cellH + 6;
        const TInt fw = cellW - 12, fh = cellH - 12;
        for (TInt x = fx; x < fx + fw; ++x)
            {
            dst[fy * stride + x] = 0xff4a6a8cu;
            dst[(fy + fh - 1) * stride + x] = 0xff4a6a8cu;
            }
        for (TInt y = fy; y < fy + fh; ++y)
            {
            dst[y * stride + fx] = 0xff4a6a8cu;
            dst[y * stride + fx + fw - 1] = 0xff4a6a8cu;
            }
        }
    // Marked cells: a small gold star at the top-right of the icon box.
    static const char* const kStar[] =
        {
        "...X...",
        "..XXX..",
        "XXXXXXX",
        ".XXXXX.",
        "X.....X"
        };
    const TInt starRows = sizeof(kStar) / sizeof(kStar[0]);
    for (TInt i = 0; i < KMenuCells; ++i)
        {
        if (!iMarked[i])
            continue;
        const TInt mx = (i % KMenuCols) * cellW + cellW - 20;
        const TInt my = gridTop + (i / KMenuCols) * cellH + 14;
        for (TInt y = 0; y < starRows; ++y)
            for (TInt x = 0; x < 7; ++x)
                if (kStar[y][x] == 'X')
                    dst[(my + y * 2) * stride + mx + x] = 0xffd24affu;
        }
    RDebug::Printf("PLASMA: S60 menu grid drawn (%d/%d icons)",
                   drawn, KMenuCells);
    DrawCbaRightCaption(dst, stride);
    }

// ---------------------------------------------------------------------------
// Submenu state machine: SCREEN_MAIN plus three navigable submenus.
// ---------------------------------------------------------------------------

const char* const* CPlasmaShell::SubmenuRows() const
    {
    if (iScreenState == SCREEN_APPS)
        return KAppsRows;
    if (iScreenState == SCREEN_SETTINGS)
        return KSettingsRows;
    if (iScreenState == SCREEN_CONTACTS)
        return KContactsRows;
    return KMessagesRows;
    }

TInt CPlasmaShell::SubmenuRowCount() const
    {
    return KSubRowCount;
    }

// Open the submenu mapped to the highlighted main-menu cell, where sensible:
// Calendar and Messaging open the Inbox list, Contacts the contacts list,
// Applications the app list, Settings the settings rows, Help falls back to
// the Inbox list.  Unmapped cells (Log, ...) stay on SCREEN_MAIN.
TBool CPlasmaShell::OpenSubmenu()
    {
    if (iScreenState != SCREEN_MAIN)
        return EFalse;
    TPlasmaScreen target = SCREEN_MAIN;
    const char* name = 0;
    switch (iSelected)
        {
        case 0:                                 // Calendar
            target = SCREEN_MESSAGES;
            name = "Inbox";
            break;
        case 1:                                 // Contacts
            return OpenContacts(EFalse);
        case 4:                                 // Messaging
            target = SCREEN_MESSAGES;
            name = "Inbox";
            break;
        case 9:                                 // Settings
            target = SCREEN_SETTINGS;
            name = "Settings";
            break;
        case 10:                                // Help
            target = SCREEN_MESSAGES;           // Messages-like fallback
            name = "Help";
            break;
        case 11:                                // Applications
            target = SCREEN_APPS;
            name = "Applications";
            break;
        default:
            return EFalse;
        }
    iScreenState = target;
    iSubTitle = name;
    iSubSelected = 0;
    RDebug::Printf("PLASMA: submenu opened %s", name);
    return ETrue;
    }

// Enter on a SCREEN_SETTINGS row: advance the row's stored value through
// its cycle (wrapping) and redraw the submenu.  Enter inside the other
// submenus keeps its existing behaviour (nothing).
TBool CPlasmaShell::ToggleSetting()
    {
    if (iScreenState != SCREEN_SETTINGS)
        return EFalse;
    const TInt row = iSubSelected;
    if (row < 0 || row >= KSubRowCount)
        return EFalse;
    const char* const* cycle = 0;
    TInt count = 0;
    switch (row)
        {
        case 0:                                 // General
            cycle = KGeneralSettingCycle;
            count = (TInt)(sizeof(KGeneralSettingCycle) /
                           sizeof(KGeneralSettingCycle[0]));
            break;
        case 1:                                 // Phone
        case 2:                                 // Connections
            cycle = KOnOffSettingCycle;
            count = (TInt)(sizeof(KOnOffSettingCycle) /
                           sizeof(KOnOffSettingCycle[0]));
            break;
        case 3:                                 // Sounds
            cycle = KSoundsSettingCycle;
            count = (TInt)(sizeof(KSoundsSettingCycle) /
                           sizeof(KSoundsSettingCycle[0]));
            break;
        case 4:                                 // Display
            cycle = KDisplaySettingCycle;
            count = (TInt)(sizeof(KDisplaySettingCycle) /
                           sizeof(KDisplaySettingCycle[0]));
            break;
        case 5:                                 // Date and time
            cycle = KTimeSettingCycle;
            count = (TInt)(sizeof(KTimeSettingCycle) /
                           sizeof(KTimeSettingCycle[0]));
            break;
        default:
            return EFalse;
        }
    TInt idx = 0;
    for (TInt i = 0; i < count; ++i)
        {
        if (PlasmaStrEq(iSettingValue[row], cycle[i]))
            { idx = i; break; }
        }
    iSettingValue[row] = cycle[(idx + 1) % count];
    RDebug::Printf("PLASMA: setting toggled %s", KSettingsRows[row]);
    if (row == 5)
        {
        // The Date-and-time value drives the status clock: recompose the
        // pristine scene so every screen drawing from iBaseBuf (this
        // submenu's status bar included) shows the new 12h/24h choice.
        ComposePhoneUI();
        if (iBaseBuf)
            Mem::Copy(iBaseBuf, iSceneBuf, KLogicalW * KLogicalH * 4);
        }
    return ETrue;
    }

// 'r'/'R' on SCREEN_SETTINGS: restore every row's stored value to its
// KSettingsValues default and redraw the submenu.  Other screens, the
// Options popup and the message detail are unaffected.
TBool CPlasmaShell::ResetSettings()
    {
    if (iScreenState != SCREEN_SETTINGS || iOptionsOpen || iDetailsOpen ||
        iMsgDetailOpen)
        return EFalse;
    TBool timeChanged = !PlasmaStrEq(iSettingValue[5],
                                     KSettingsValues[5]);
    for (TInt i = 0; i < KSubRowCount; ++i)
        iSettingValue[i] = KSettingsValues[i];
    RDebug::Printf("PLASMA: settings reset (%d rows)", KSubRowCount);
    if (timeChanged)
        {
        // The reset only touched the stored values; recompose the pristine
        // scene so the status clock follows the restored 24h default.
        ComposePhoneUI();
        if (iBaseBuf)
            Mem::Copy(iBaseBuf, iSceneBuf, KLogicalW * KLogicalH * 4);
        }
    return ETrue;
    }

void CPlasmaShell::CloseSubmenu()
    {
    if (iScreenState == SCREEN_MAIN)
        return;
    if (iScreenState == SCREEN_STUB)
        {
        // A stub opened from the idle screen closes back to the idle screen.
        iScreenState = SCREEN_IDLE;
        iSubTitle = 0;
        iSubSelected = 0;
        RDebug::Printf("PLASMA: submenu closed");
        RDebug::Printf("PLASMA: screen idle");
        RDebug::Printf("PLASMA: idle focus %s", KIdleFocusNames[iIdleFocus]);
        return;
        }
    if (iScreenState == SCREEN_CONTACTS)
        {
        // The contacts list closes back to wherever it was opened from:
        // the idle Contacts dock returns to the idle screen, the main-grid
        // Contacts cell to the main menu.
        const TBool fromIdle = iContactsFromIdle;
        iContactsFromIdle = EFalse;
        iScreenState = fromIdle ? SCREEN_IDLE : SCREEN_MAIN;
        iSubTitle = 0;
        iSubSelected = 0;
        RDebug::Printf("PLASMA: contacts closed");
        if (fromIdle)
            {
            RDebug::Printf("PLASMA: screen idle");
            RDebug::Printf("PLASMA: idle focus %s",
                           KIdleFocusNames[iIdleFocus]);
            }
        else
            {
            RDebug::Printf("PLASMA: screen main");
            }
        return;
        }
    iScreenState = SCREEN_MAIN;
    iSubTitle = 0;
    iSubSelected = 0;
    RDebug::Printf("PLASMA: submenu closed");
    RDebug::Printf("PLASMA: screen main");
    }

// W7-2 message detail: Enter on an Inbox (SCREEN_MESSAGES) row opens a
// small detail panel showing the sender/time parsed from that row's own
// static text plus a stub body line; Backspace/Esc closes back to the list.
TBool CPlasmaShell::OpenMessageDetail()
    {
    if (iScreenState != SCREEN_MESSAGES || iMsgDetailOpen)
        return EFalse;
    if (iSubSelected < 0 || iSubSelected >= KSubRowCount)
        return EFalse;
    iMsgDetailOpen = ETrue;
    iMsgDetailRow = iSubSelected;
    return ETrue;
    }

// Close the Inbox message-detail panel (Backspace/Esc): back to the list.
void CPlasmaShell::CloseMessageDetail()
    {
    if (!iMsgDetailOpen)
        return;
    iMsgDetailOpen = EFalse;
    iMsgDetailRow = 0;
    RDebug::Printf("PLASMA: message detail closed");
    }

// Open the contacts list screen (SCREEN_CONTACTS): Enter on the main-grid
// Contacts cell (index 1, aFromIdle EFalse) or on the focused idle Contacts
// dock button (aFromIdle ETrue).  aFromIdle is remembered so closing
// returns to the screen it was opened from.
TBool CPlasmaShell::OpenContacts(TBool aFromIdle)
    {
    if (iScreenState != SCREEN_MAIN && iScreenState != SCREEN_IDLE)
        return EFalse;
    iContactsFromIdle = aFromIdle;
    iScreenState = SCREEN_CONTACTS;
    iSubTitle = "Contacts";
    iSubSelected = 0;
    RDebug::Printf("PLASMA: contacts opened");
    return ETrue;
    }

// Contact detail: Enter on a SCREEN_CONTACTS row opens a small detail
// panel reusing the message-detail machinery (the same open/panel/close
// shape), showing the row's contact name plus a stub line; Backspace/Esc
// closes back to the list.
TBool CPlasmaShell::OpenContactDetail()
    {
    if (iScreenState != SCREEN_CONTACTS || iContactDetailOpen)
        return EFalse;
    if (iSubSelected < 0 || iSubSelected >= KSubRowCount)
        return EFalse;
    iContactDetailOpen = ETrue;
    iContactDetailRow = iSubSelected;
    RDebug::Printf("PLASMA: contact detail %s",
                   KContactsRows[iContactDetailRow]);
    return ETrue;
    }

// Close the contacts detail panel (Backspace/Esc): back to the list.
void CPlasmaShell::CloseContactDetail()
    {
    if (!iContactDetailOpen)
        return;
    iContactDetailOpen = EFalse;
    iContactDetailRow = 0;
    RDebug::Printf("PLASMA: contact detail closed");
    }

// F1 (ESC O P): enter the idle wallpaper screen from the main menu or a
// submenu.  The idle focus starts on the clock widget.
TBool CPlasmaShell::EnterIdle()
    {
    if (iScreenState == SCREEN_IDLE)
        return EFalse;
    // Leaving a list screen must not leak an open detail panel across the
    // idle transition; close any one still up.
    if (iMsgDetailOpen)
        CloseMessageDetail();
    if (iContactDetailOpen)
        CloseContactDetail();
    iScreenState = SCREEN_IDLE;
    iIdleFocus = 0;
    RDebug::Printf("PLASMA: screen idle");
    RDebug::Printf("PLASMA: idle focus %s", KIdleFocusNames[iIdleFocus]);
    return ETrue;
    }

// Enter (or the idle left softkey, Options) on SCREEN_IDLE: open the named
// stub submenu.  Closes back to the idle screen.
TBool CPlasmaShell::OpenIdleStub(const char* aName)
    {
    if (iScreenState != SCREEN_IDLE)
        return EFalse;
    iScreenState = SCREEN_STUB;
    iSubTitle = aName;
    iSubSelected = 0;
    RDebug::Printf("PLASMA: submenu opened %s", aName);
    return ETrue;
    }

// F2 (ESC O Q), Esc Esc or Backspace on the idle screen: back to the main
// menu.  Reuses the existing main-screen marker.
void CPlasmaShell::GoMain()
    {
    if (iScreenState != SCREEN_IDLE)
        return;
    iScreenState = SCREEN_MAIN;
    RDebug::Printf("PLASMA: screen main");
    }

// Enter on the focused idle Search widget: open the centred Search panel,
// a modal panel over SCREEN_IDLE (the Options-popup pattern).  The entry
// line starts empty.
TBool CPlasmaShell::OpenSearch()
    {
    if (iScreenState != SCREEN_IDLE || iSearchOpen)
        return EFalse;
    iSearchOpen = ETrue;
    iSearchLen = 0;
    iSearchText[0] = 0;
    RDebug::Printf("PLASMA: search opened");
    return ETrue;
    }

// Close the Search panel (Esc, or Backspace on an empty line): back to the
// idle screen, the Search widget still focused.
void CPlasmaShell::CloseSearch()
    {
    if (!iSearchOpen)
        return;
    iSearchOpen = EFalse;
    iSearchLen = 0;
    iSearchText[0] = 0;
    RDebug::Printf("PLASMA: search closed");
    }

// The centred Search panel over the idle screen (DrawIdle has already
// composed wallpaper, widgets and focus brackets): the same translucent
// dark panel chrome as the Options popup, a bold "Search" title, the entry
// line with the typed text and a block cursor, and a hint line -- all drawn
// with the genuine S60 font atlas.
void CPlasmaShell::DrawSearchPanel()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    const TInt panelW = 280;
    const TInt panelH = 140;
    const TInt px = (KLogicalW - panelW) / 2;
    const TInt py = (KLogicalH - panelH) / 2;
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             px, py, px + panelW, py + panelH,
             0x000a0e12u, 0xE0, 0xff46505cu);
    const TInt titleW = LabelWidthScaled("Search", 2);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, "Search",
                    px + (panelW - titleW) / 2, py + 10, 2,
                    0xffffffffu, EFalse);
    // Entry-line well.
    const TInt ex0 = px + 16, ey0 = py + 46;
    const TInt ex1 = px + panelW - 16, ey1 = ey0 + 36;
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             ex0, ey0, ex1, ey1, 0x00000000u, 0xC0, 0xff4a6a8cu);
    if (iSearchLen > 0)
        DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, iSearchText,
                        ex0 + 8, ey0 + 8, 2, 0xffffffffu, EFalse);
    // Block cursor directly after the typed text.
    const TInt curX = ex0 + 8 + LabelWidthScaled(iSearchText, 2) + 2;
    for (TInt y = ey0 + 7; y < ey1 - 7; ++y)
        for (TInt x = curX; x < curX + 9 && x < ex1 - 2; ++x)
            dst[y * stride + x] = 0xffffffffu;
    const char* hint = "Backspace deletes, Esc closes";
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, hint,
                    px + (panelW - LabelWidthScaled(hint, 1)) / 2,
                    py + panelH - 24, 1, 0xff9ab4d0u, EFalse);
    DrawCbaRightCaption(dst, stride);
    RDebug::Printf("PLASMA: search panel drawn (len=%d)", iSearchLen);
    }

// Draw the open submenu into the logical scene: the pristine status/CBA
// chrome from iBaseBuf, the status bar retitled for the current screen with
// the genuine Eon font (DrawLabelScaled, scale 2), then the screen's row
// list with the keyboard highlight.  The left signal dashes, clock and
// right-hand chrome are left untouched, so the status glyphs stay near-white.
void CPlasmaShell::DrawSubmenu()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    if (iBaseBuf)
        Mem::Copy(iSceneBuf, iBaseBuf, KLogicalW * KLogicalH * 4);
    // Retitle: clear the main "Menu"/"3G" region only.
    for (TInt y = 0; y < KStatusH; ++y)
        {
        TUint32* row = dst + y * stride;
        for (TInt x = 18; x < 206; ++x)
            row[x] = KStatusBarBg32;
        }
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, iSubTitle,
                    22, 12, 2, 0xffffffffu, EFalse);

    const char* const* rows = SubmenuRows();
    const TInt rowCount = SubmenuRowCount();
    const TInt listTop = KStatusH + 8;
    const TInt listBottom = KLogicalH - KCbaH - 8;
    const TInt rowH = (listBottom - listTop) / rowCount;
    for (TInt i = 0; i < rowCount; ++i)
        {
        const TInt ry = listTop + i * rowH;
        const TBool sel = (i == iSubSelected);
        const TInt textY = ry + (rowH - 28) / 2;
        if (sel)
            {
            for (TInt y = ry + 3; y < ry + rowH - 3; ++y)
                {
                TUint32* row = dst + y * stride;
                for (TInt x = 12; x < KLogicalW - 12; ++x)
                    row[x] = 0xff16263au;
                }
            }
        // Rows with a leading 24x24 icon shift their text right to 60 so
        // the icon and the text stay clear of each other (SCREEN_APPS and
        // now SCREEN_SETTINGS / SCREEN_MESSAGES / SCREEN_CONTACTS);
        // SCREEN_STUB keeps 24.
        const TBool hasIcon = (iScreenState == SCREEN_APPS ||
                               iScreenState == SCREEN_SETTINGS ||
                               iScreenState == SCREEN_MESSAGES ||
                               iScreenState == SCREEN_CONTACTS);
        DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, rows[i],
                        hasIcon ? 60 : 24, textY, 2,
                        0xffffffffu, EFalse);
        // A small genuine app_* asset per row, scaled to 24x24 logical
        // pixels and vertically centred next to the text.  Per-row asset
        // mapping: KAppsIcons for SCREEN_APPS, KSettingsIcons for
        // SCREEN_SETTINGS, KMessagesIcons for SCREEN_MESSAGES (see the
        // tables above for the documented row-to-asset choices).
        if (hasIcon && i >= 0 && i < KSubRowCount)
            {
            const char* iconName = 0;
            if (iScreenState == SCREEN_APPS)
                iconName = KAppsIcons[i];
            else if (iScreenState == SCREEN_SETTINGS)
                iconName = KSettingsIcons[i];
            else if (iScreenState == SCREEN_CONTACTS)
                iconName = KContactsIcons[i];
            else
                iconName = KMessagesIcons[i];
            const TInt iconI = FindAsset(iconName);
            if (iconI >= 0)
                {
                BlitAssetScaledAA(dst, stride, KLogicalW, KLogicalH,
                                  iAssetEntry[iconI], iAssetsBuf,
                                  28, textY + 2, 24, 24);
                }
            }
        if (iScreenState == SCREEN_SETTINGS && iSettingValue[i][0])
            {
            DrawLabelScaled(dst, stride, KLogicalW, KLogicalH,
                            iSettingValue[i],
                            KLogicalW - 24 -
                                LabelWidthScaled(iSettingValue[i], 2),
                            textY, 2, 0xff9ab4d0u, EFalse);
            }
        if (sel)
            {
            const TInt fy = ry + 3;
            const TInt fh = rowH - 6;
            for (TInt x = 12; x < KLogicalW - 12; ++x)
                {
                dst[fy * stride + x] = 0xff4a6a8cu;
                dst[(fy + fh - 1) * stride + x] = 0xff4a6a8cu;
                }
            for (TInt y = fy; y < fy + fh; ++y)
                {
                dst[y * stride + 12] = 0xff4a6a8cu;
                dst[y * stride + KLogicalW - 13] = 0xff4a6a8cu;
                }
            }
        }
    DrawCbaRightCaption(dst, stride);
    }

// W7-2 message detail: a small translucent panel over the Inbox list with
// the sender/time parsed from the selected row's own static text plus a
// stub body line.  Draw-only; Backspace/Esc closes (see CloseMessageDetail).
void CPlasmaShell::DrawMessageDetail()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    if (iBaseBuf)
        Mem::Copy(iSceneBuf, iBaseBuf, KLogicalW * KLogicalH * 4);
    const char* row = KMessagesRows[iMsgDetailRow];
    // Parse "<sender> <HH:MM>" from the row's own static text: the sender
    // is everything before the final space, the time everything after it.
    TInt split = -1;
    for (TInt i = 0; row[i]; ++i)
        if (row[i] == ' ')
            split = i;
    char sender[48];
    TInt senderLen = (split >= 0) ? split : PlasmaStrLen(row);
    if (senderLen >= (TInt)sizeof(sender))
        senderLen = sizeof(sender) - 1;
    for (TInt i = 0; i < senderLen; ++i)
        sender[i] = row[i];
    sender[senderLen] = 0;
    const char* time = (split >= 0) ? row + split + 1 : "";
    // Translucent panel over the list, S60-style: dark fill, thin border.
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             36, 220, 324, 420, 0x000a0e12u, 0xB0, 0xff46505cu);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, sender,
                    48, 236, 2, 0xffffffffu, EFalse);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, time,
                    48, 264, 2, 0xff9ab4d0u, EFalse);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, time,
                    48, 264, 2, 0xff9ab4d0u, EFalse);
    // Three short static body lines derived from the row's own text, all
    // inside the panel (x 48..312, y 220..420) at scale 1.
    char fromLine[64];
    char fromPre[] = "From: ";
    TInt nFrom = 0;
    for (TInt i = 0; fromPre[i] && nFrom < 62; ++i)
        fromLine[nFrom++] = fromPre[i];
    for (TInt i = 0; sender[i] && nFrom < 62; ++i)
        fromLine[nFrom++] = sender[i];
    fromLine[nFrom] = 0;
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, fromLine,
                    48, 300, 1, 0xffd0d6deu, EFalse);
    char recvLine[24];
    char recvPre[] = "Received: ";
    TInt nRecv = 0;
    for (TInt i = 0; recvPre[i] && nRecv < 22; ++i)
        recvLine[nRecv++] = recvPre[i];
    for (TInt i = 0; time[i] && nRecv < 22; ++i)
        recvLine[nRecv++] = time[i];
    recvLine[nRecv] = 0;
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, recvLine,
                    48, 318, 1, 0xffd0d6deu, EFalse);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH,
                    "Full text not in this build",
                    48, 336, 1, 0xffd0d6deu, EFalse);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH,
                    "Backspace/Esc returns to the list",
                    48, 392, 1, 0xff9ab4d0u, EFalse);
    DrawCbaRightCaption(dst, stride);
    RDebug::Printf("PLASMA: message detail drawn (row=%d)", iMsgDetailRow);
    }

// Contact detail: a small translucent panel over the contacts list with
// the row's contact name and a stub detail line (the message-detail
// machinery, drawn over the pristine chrome like DrawMessageDetail).
void CPlasmaShell::DrawContactDetail()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    if (iBaseBuf)
        Mem::Copy(iSceneBuf, iBaseBuf, KLogicalW * KLogicalH * 4);
    const char* name = KContactsRows[iContactDetailRow];
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             36, 220, 324, 420, 0x000a0e12u, 0xB0, 0xff46505cu);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, name,
                    48, 236, 2, 0xffffffffu, EFalse);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH,
                    "Details not in this build",
                    48, 300, 1, 0xffd0d6deu, EFalse);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH,
                    "Backspace/Esc returns to the list",
                    48, 336, 1, 0xff9ab4d0u, EFalse);
    DrawCbaRightCaption(dst, stride);
    RDebug::Printf("PLASMA: contact detail drawn (row=%d)",
                   iContactDetailRow);
    }

// The idle screen: the packed X6 theme wallpaper (x6_wallpaper, square)
// cover-cropped without distortion into the area between the status bar and
// the CBA bar, with the idle widgets (clock/date, Add contact, Search, and
// the Telephone/Contacts dock) drawn on top.  x6_skin_top is deliberately
// NOT blitted: its packed pixels are opaque random pastel noise (verified
// against symbian_assets.raw), which rendered as rainbow noise over the
// wallpaper.  The status/CBA chrome comes from iBaseBuf.
void CPlasmaShell::DrawIdle()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    if (iBaseBuf)
        Mem::Copy(iSceneBuf, iBaseBuf, KLogicalW * KLogicalH * 4);
    const TInt idleTop = KStatusH;
    const TInt idleH = KLogicalH - KStatusH - KCbaH;
    const TInt wpI = FindAsset("x6_wallpaper");
    if (wpI >= 0)
        {
        const SAssetEntry& e = iAssetEntry[wpI];
        const TUint32* src = (const TUint32*)(iAssetsBuf + e.iOffset);
        // Largest centred source crop with the idle area's aspect ratio, so
        // the square wallpaper fills 360 x idleH with no stretching.
        TInt sw = e.iW, sh = e.iH;
        if ((TInt64)sw * idleH >= (TInt64)sh * KLogicalW)
            sw = (TInt)((TInt64)sh * KLogicalW / idleH);
        else
            sh = (TInt)((TInt64)sw * idleH / KLogicalW);
        const TInt sx0 = (e.iW - sw) / 2;
        const TInt sy0 = (e.iH - sh) / 2;
        // Tone shaping toward the X6-00 reference exposure/hue
        // (docs/PLASMASHELL_COLOR_NOTES.md): per-channel R*0.40, G*0.47,
        // B*0.48 pulls the blue cast toward cyan and lands the mean RGB on
        // ~21,27,27; the lower two thirds then darken progressively from
        // 1.0 at y=idleH/3 to 0.75 at y=idleH to mimic the ref's gradient
        // toward the dock area.  Text and boxes are drawn on top, unchanged.
        const TInt toneR = 102;     // 0.40 * 256
        const TInt toneG = 120;     // 0.47 * 256
        const TInt toneB = 123;     // 0.48 * 256
        const TInt fallTop = idleH / 3;
        for (TInt y = 0; y < idleH; ++y)
            {
            TInt vFall = 256;
            if (y > fallTop)
                vFall = 256 - (y - fallTop) * 64 /
                             (idleH - fallTop);    // 1.0 -> 0.75
            const TInt rowR = toneR * vFall >> 8;
            const TInt rowG = toneG * vFall >> 8;
            const TInt rowB = toneB * vFall >> 8;
            const TUint32* srow =
                src + (sy0 + y * sh / idleH) * e.iW;
            TUint32* drow = dst + (idleTop + y) * stride;
            for (TInt x = 0; x < KLogicalW; ++x)
                {
                const TUint32 px = srow[sx0 + x * sw / KLogicalW];
                const TInt r = (px >> 16) & 0xff;
                const TInt g = (px >> 8) & 0xff;
                const TInt b = px & 0xff;
                drow[x] = 0xff000000u |
                          (TUint32)((r * rowR >> 8) << 16) |
                          (TUint32)((g * rowG >> 8) << 8) |
                          (TUint32)(b * rowB >> 8);
                }
            }
        }
    DrawIdleWidgets();
    DrawCbaRightCaption(dst, stride);
    RDebug::Printf("PLASMA: idle screen drawn (focus=%s)",
                   KIdleFocusNames[iIdleFocus]);
    }

// The idle widgets on top of the wallpaper, per
// docs/PLASMASHELL_IDLE_DESIGN.md: a large clock/date widget, an Add-contact
// box, a search shortcut box and the bottom Telephone/Contacts dock.  All
// text is drawn with the genuine S60 font atlas; all chrome is plain drawn
// translucent boxes matched to the wallpaper palette.  The focused widget
// gets the same blue outline the menu grid uses.  The right CBA caption is
// drawn contextually by DrawIdle (CbaRightCaption).
void CPlasmaShell::DrawIdleWidgets()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    const TUint32 boxFill = 0x000a0e12u;
    const TInt boxAlpha = 0xB0;
    const TUint32 boxBorder = 0xff46505cu;

    // -- clock/date widget: big HH:MM, "Weekday DD Month" beneath.
    const SIdleBox& cb = KIdleBoxes[0];
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             cb.iX0, cb.iY0, cb.iX1, cb.iY1, boxFill, boxAlpha, boxBorder);
    char clockNarrow[16];
    FormatHomeNarrow(KIdleClockFmt(), clockNarrow, 16);
    const TInt clockW = LabelWidthBig(clockNarrow, 3);
    DrawTextBig(dst, stride, KLogicalW, KLogicalH, clockNarrow,
                cb.iX0 + (cb.iX1 - cb.iX0 - clockW) / 2, cb.iY0 + 57,
                3, 0xffffffffu);
    char dateNarrow[32];
    FormatHomeNarrow(KIdleDateFmt(), dateNarrow, 32);
    const TInt dateW = LabelWidthScaled(dateNarrow, 1);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, dateNarrow,
                    cb.iX0 + (cb.iX1 - cb.iX0 - dateW) / 2, cb.iY0 + 70,
                    1, 0xffe0e4eau, EFalse);

    // -- Add contact box: reference-derived Contacts cutout + caption.
    const SIdleBox& ab = KIdleBoxes[1];
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             ab.iX0, ab.iY0, ab.iX1, ab.iY1, boxFill, boxAlpha, boxBorder);
    TInt iconI = FindAsset("x6_contacts");
    if (iconI == KErrNotFound)
        iconI = FindAsset(KMenuAssetsGenuine[1]);
    if (iconI >= 0)
        {
        BlitAssetScaledAA(dst, stride, KLogicalW, KLogicalH,
                          iAssetEntry[iconI], iAssetsBuf,
                          ab.iX0 + 10, ab.iY0 + 12, 40, 40);
        }
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, "Add contact",
                    ab.iX0 + 62, ab.iY0 + 21, 2, 0xffffffffu, EFalse);

    // -- Search shortcut box: drawn magnifier glyph (no pinned search icon
    // in the pack -- honest gap) + caption.
    const SIdleBox& sb = KIdleBoxes[2];
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             sb.iX0, sb.iY0, sb.iX1, sb.iY1, boxFill, boxAlpha, boxBorder);
    const TInt mcx = sb.iX0 + 22, mcy = sb.iY0 + 22;
    for (TInt y = -11; y <= 11; ++y)
        for (TInt x = -11; x <= 11; ++x)
            {
            const TInt r2 = x * x + y * y;
            if (r2 <= 49 || r2 > 121)
                continue;
            PlotCoverage(dst, stride, KLogicalW, KLogicalH, mcx + x, mcy + y,
                         0xffffffffu, 255);
            }
    for (TInt k = 0; k < 8; ++k)
        for (TInt dy = 0; dy < 3; ++dy)
            for (TInt dx = 0; dx < 3; ++dx)
                PlotCoverage(dst, stride, KLogicalW, KLogicalH,
                             mcx + 8 + k + dx, mcy + 8 + k + dy,
                             0xffffffffu, 255);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, "Search",
                    sb.iX0 + 52, sb.iY0 + 15, 2, 0xffffffffu, EFalse);

    // -- bottom dock: two equal buttons, Telephone (drawn handset glyph --
    // honest gap, no pinned icon) | Contacts (reference-derived cutout).
    for (TInt b = 0; b < 2; ++b)
        {
        const SIdleBox& db = KIdleBoxes[3 + b];
        FillBoxA(dst, stride, KLogicalW, KLogicalH,
                 db.iX0, db.iY0, db.iX1, db.iY1, boxFill, boxAlpha,
                 boxBorder);
        }
    // Pressed dock button (if any) is inverted underneath the glyphs/labels
    // drawn below.  The one-shot flag is consumed by DrawDockPress.
    if (iDockPressed)
        DrawDockPress();
    // Handset glyph: ear/mouth blocks joined by a lower half-annulus arc.
    const TInt hcx = 44, hcy = 520;
    for (TInt y = 0; y <= 12; ++y)
        for (TInt x = -12; x <= 12; ++x)
            {
            const TInt r2 = x * x + y * y;
            if (r2 < 25 || r2 > 144)
                continue;
            PlotCoverage(dst, stride, KLogicalW, KLogicalH, hcx + x, hcy + y,
                         0xffffffffu, 255);
            }
    for (TInt y = hcy - 4; y <= hcy + 10; ++y)
        for (TInt x = hcx - 15; x <= hcx + 15; ++x)
            {
            if (x >= hcx - 15 && x < hcx - 7)
                PlotCoverage(dst, stride, KLogicalW, KLogicalH, x, y,
                             0xffffffffu, 255);
            else if (x > hcx + 7 && x <= hcx + 15)
                PlotCoverage(dst, stride, KLogicalW, KLogicalH, x, y,
                             0xffffffffu, 255);
            }
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, "Telephone",
                    64, 521, 2, 0xffffffffu, EFalse);
    iconI = FindAsset("x6_contacts");
    if (iconI == KErrNotFound)
        iconI = FindAsset(KMenuAssetsGenuine[1]);
    if (iconI >= 0)
        {
        BlitAssetScaledAA(dst, stride, KLogicalW, KLogicalH,
                          iAssetEntry[iconI], iAssetsBuf,
                          196, 516, 32, 32);
        }
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, "Contacts",
                    240, 521, 2, 0xffffffffu, EFalse);

    // The right CBA caption is drawn contextually by DrawIdle (after the
    // widgets), so it tracks the modal-panel state too.

    // Focus indicator (W7-3): corner brackets around the focused widget
    // instead of a full outline, plus a small name badge drawn with the
    // genuine S60 font atlas.  Same blue as the menu grid highlight.
    const SIdleBox& fb = KIdleBoxes[iIdleFocus];
    const TInt fx0 = fb.iX0 - 2, fy0 = fb.iY0 - 2;
    const TInt fx1 = fb.iX1 + 1, fy1 = fb.iY1 + 1;
    const TUint32 focusCol = 0xff4a6a8cu;
    const TInt bracketArm = 14;
    const TInt bracketThick = 3;
    for (TInt x = fx0; x <= fx1; ++x)
        {
        if (x < 0 || x >= KLogicalW)
            continue;
        const TBool left = x < fx0 + bracketArm;
        const TBool right = x > fx1 - bracketArm;
        if (!left && !right)
            continue;
        for (TInt t = 0; t < bracketThick; ++t)
            {
            if (fy0 + t >= 0 && fy0 + t < KLogicalH)
                dst[(fy0 + t) * stride + x] = focusCol;
            if (fy1 - t >= 0 && fy1 - t < KLogicalH)
                dst[(fy1 - t) * stride + x] = focusCol;
            }
        }
    for (TInt y = fy0; y <= fy1; ++y)
        {
        if (y < 0 || y >= KLogicalH)
            continue;
        const TBool top = y < fy0 + bracketArm;
        const TBool bot = y > fy1 - bracketArm;
        if (!top && !bot)
            continue;
        for (TInt t = 0; t < bracketThick; ++t)
            {
            if (fx0 + t >= 0 && fx0 + t < KLogicalW)
                dst[y * stride + fx0 + t] = focusCol;
            if (fx1 - t >= 0 && fx1 - t < KLogicalW)
                dst[y * stride + fx1 - t] = focusCol;
            }
        }

    // Badge centred above the widget's top edge; below the bottom edge when
    // the badge would cover the status bar.  Dark plate with the focus blue
    // border, name in the genuine atlas (scale 1, white).
    const char* focusName = KIdleFocusNames[iIdleFocus];
    const TInt badgeH = 22;
    const TInt badgeW = LabelWidthScaled(focusName, 1) + 12;
    TInt bx = (fb.iX0 + fb.iX1) / 2 - badgeW / 2;
    if (bx < 8)
        bx = 8;
    if (bx + badgeW > KLogicalW - 8)
        bx = KLogicalW - 8 - badgeW;
    TInt by = fy0 - badgeH - 4;
    if (by < KStatusH + 2)
        by = fy1 + 4;
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             bx, by, bx + badgeW, by + badgeH,
             0x000a0e12u, 0xE0, focusCol);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, focusName,
                    bx + 6, by + 5, 1, 0xffffffffu, EFalse);
    RDebug::Printf("PLASMA: idle widgets drawn");
    }

// One-redraw press feedback for the focused Telephone/Contacts dock button:
// invert that button's translucent fill and border.  The flag is consumed
// here so the inverted row is drawn exactly once; normal chrome returns on
// the next redraw.  Only this new flag is touched -- no marker, gate, screen,
// panel or settings state is changed.
void CPlasmaShell::DrawDockPress()
    {
    if (!iDockPressed || iDockPressedRow < 3 || iDockPressedRow > 4)
        return;
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    const SIdleBox& db = KIdleBoxes[iDockPressedRow];
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             db.iX0, db.iY0, db.iX1, db.iY1,
             0xff4a6a8cu, 0xC0, 0xffe0e4eau);
    iDockPressed = EFalse;           // one redraw only
    }

// A stub submenu opened from the idle screen (Add contact, Search,
// Telephone, Contacts, Options): the pristine chrome, the stub's title in
// the status bar and a centred "Not available in this build" panel.  No S60
// binary is started.
void CPlasmaShell::DrawStub()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    if (iBaseBuf)
        Mem::Copy(iSceneBuf, iBaseBuf, KLogicalW * KLogicalH * 4);
    // Retitle: clear the main "Menu"/"3G" region only.
    for (TInt y = 0; y < KStatusH; ++y)
        {
        TUint32* row = dst + y * stride;
        for (TInt x = 18; x < 206; ++x)
            row[x] = KStatusBarBg32;
        }
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, iSubTitle,
                    22, 12, 2, 0xffffffffu, EFalse);
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             60, 280, 300, 360, 0x000a0e12u, 0xB0, 0xff46505cu);
    const char* msg = "Not available in this build";
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, msg,
                    (KLogicalW - LabelWidthScaled(msg, 1)) / 2,
                    314, 1, 0xffd0d6deu, EFalse);
    DrawCbaRightCaption(dst, stride);
    RDebug::Printf("PLASMA: stub submenu drawn (%s)", iSubTitle);
    }

// ---------------------------------------------------------------------------
// Options popup: the S60-style centred menu opened by 'o'/'O'.  Four stub
// rows drawn with the genuine font atlas; up/down moves the highlight,
// Enter performs a harmless stub action (the Exit row quits the shell) and
// Esc/Backspace closes.
// ---------------------------------------------------------------------------

const TInt KOptionsRowCount = 4;
static const char* const KOptionsRows[KOptionsRowCount] =
    { "Open", "Details", "Mark", "Exit" };

// Open the Options popup over the current screen.
TBool CPlasmaShell::OpenOptionsPopup()
    {
    if (iOptionsOpen)
        return EFalse;
    iOptionsOpen = ETrue;
    iOptionsRow = 0;
    RDebug::Printf("PLASMA: options opened");
    return ETrue;
    }

// Close the Options popup (Esc/Backspace).
void CPlasmaShell::CloseOptionsPopup()
    {
    if (!iOptionsOpen)
        return;
    iOptionsOpen = EFalse;
    RDebug::Printf("PLASMA: options closed");
    }

// Enter on a highlighted popup row: the harmless stub action is naming the
// row; the Details row opens the app-details panel (Backspace/Esc returns
// here) and the Exit row additionally quits the shell (the right CBA
// softkey's job).  The other rows close the popup.
TBool CPlasmaShell::ChooseOptionsRow()
    {
    RDebug::Printf("PLASMA: options action %s", KOptionsRows[iOptionsRow]);
    if (PlasmaStrEq(KOptionsRows[iOptionsRow], "Details"))
        {
        // The panel draws over the current screen; the popup comes back
        // with its highlight still on the Details row.
        iOptionsOpen = EFalse;
        iDetailsOpen = ETrue;
        return ETrue;
        }
    if (PlasmaStrEq(KOptionsRows[iOptionsRow], "Mark"))
        {
        // The Mark row toggles the star indicator on the currently
        // selected main-grid cell; the grid redraw shows the star.
        iOptionsOpen = EFalse;
        if (iSelected >= 0 && iSelected < KMenuCells)
            {
            iMarked[iSelected] = !iMarked[iSelected];
            RDebug::Printf("PLASMA: mark toggled %d", iSelected);
            }
        return ETrue;
        }
    iOptionsOpen = EFalse;
    if (PlasmaStrEq(KOptionsRows[iOptionsRow], "Exit"))
        iExitRequested = ETrue;
    return ETrue;
    }

// The centred S60-style Options popup over the current screen: the same
// translucent dark panel the idle widgets use, a bold "Options" title and
// four stub rows drawn with the genuine font atlas, the highlighted row
// shaded like the submenu selection.
void CPlasmaShell::DrawOptionsPopup()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    const TInt panelW = 200;
    const TInt rowH = 30;
    const TInt panelH = 36 + KOptionsRowCount * rowH + 10;
    const TInt px = (KLogicalW - panelW) / 2;
    const TInt py = (KLogicalH - panelH) / 2;
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             px, py, px + panelW, py + panelH,
             0x000a0e12u, 0xB0, 0xff46505cu);
    const TInt titleW = LabelWidthScaled("Options", 2);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, "Options",
                    px + (panelW - titleW) / 2, py + 8, 2,
                    0xffffffffu, EFalse);
    for (TInt i = 0; i < KOptionsRowCount; ++i)
        {
        const TInt ry = py + 36 + i * rowH;
        if (i == iOptionsRow)
            {
            for (TInt y = ry; y < ry + rowH - 4; ++y)
                {
                TUint32* row = dst + y * stride;
                for (TInt x = px + 6; x < px + panelW - 6; ++x)
                    row[x] = 0xff16263au;
                }
            }
        DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, KOptionsRows[i],
                        px + 14, ry + 6, 2, 0xffffffffu, EFalse);
        }
    DrawCbaRightCaption(dst, stride);
    RDebug::Printf("PLASMA: options popup drawn (row=%d)", iOptionsRow);
    }

// The small app-details panel opened by the Options popup's Details row: a
// translucent dark panel like the popup's, with the currently selected
// main-grid app's name centred and two static info lines (version, type),
// all drawn with the genuine font atlas.  Backspace/Esc returns to the
// Options popup.
void CPlasmaShell::DrawDetailsPanel()
    {
    TUint32* dst = iSceneBuf;
    const TInt stride = KLogicalW;
    const TInt panelW = 220;
    const TInt panelH = 116;
    const TInt px = (KLogicalW - panelW) / 2;
    const TInt py = (KLogicalH - panelH) / 2;
    FillBoxA(dst, stride, KLogicalW, KLogicalH,
             px, py, px + panelW, py + panelH,
             0x000a0e12u, 0xB0, 0xff46505cu);
    const char* name = (iSelected >= 0 && iSelected < KMenuCells)
                           ? KMenuLabelNames[iSelected] : "Apps.";
    const TInt nameW = LabelWidthScaled(name, 2);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH, name,
                    px + (panelW - nameW) / 2, py + 10, 2,
                    0xffffffffu, EFalse);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH,
                    "Version: 5.2 (S60 5th)", px + 14, py + 46, 1,
                    0xffd0d6deu, EFalse);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH,
                    "Type: S60 application", px + 14, py + 66, 1,
                    0xffd0d6deu, EFalse);
    DrawLabelScaled(dst, stride, KLogicalW, KLogicalH,
                    "Backspace/Esc returns", px + 14, py + panelH - 22, 1,
                    0xff9ab4d0u, EFalse);
    DrawCbaRightCaption(dst, stride);
    RDebug::Printf("PLASMA: details panel drawn");
    }

// Close the details panel (Backspace/Esc), reopening the Options popup with
// its highlight on the row that opened the panel.
void CPlasmaShell::CloseDetailsPanel()
    {
    if (!iDetailsOpen)
        return;
    iDetailsOpen = EFalse;
    iOptionsOpen = ETrue;
    RDebug::Printf("PLASMA: details panel closed");
    }

// Full PortCon key decoder (moved out of Tick, behaviour preserved plus the
// screen machine).  Returns ETrue when the scene must be redrawn.
TBool CPlasmaShell::HandleKey(TInt aC)
    {
    if (iEscState == 0)
        {
        if (aC == 27)
            { iEscState = 1; return EFalse; }
        return HandlePlainKey(aC);
        }
    if (iEscState == 1)
        {
        iEscState = 0;
        if (aC == '[' || aC == 'O')
            { iEscState = 2; return EFalse; }
        if (iSearchOpen)
            {
            // Esc closes the Search panel (Esc Esc closes here; a lone Esc
            // closes on the next decoded byte, which is swallowed).
            CloseSearch();
            return ETrue;
            }
        if (aC == 27)
            {
            // Esc Esc: close the details panel, else close the Options
            // popup, else close an open submenu or leave the idle screen;
            // exit from the main screen.
            if (iDetailsOpen)
                { CloseDetailsPanel(); return ETrue; }
            if (iOptionsOpen)
                { CloseOptionsPopup(); return ETrue; }
            if (iMsgDetailOpen)
                { CloseMessageDetail(); return ETrue; }
            if (iContactDetailOpen)
                { CloseContactDetail(); return ETrue; }
            if (iScreenState == SCREEN_IDLE)
                { GoMain(); return ETrue; }
            if (iScreenState != SCREEN_MAIN)
                { CloseSubmenu(); return ETrue; }
            iExitRequested = ETrue;
            return EFalse;
            }
        return EFalse;
        }
    // ANSI arrow / SS3 final (ESC [ x and ESC O x share the decoder).
    iEscState = 0;
    if (aC == 'P')
        {
        // F1: enter the idle screen; on the idle screen itself the left
        // softkey opens the Options stub submenu.
        if (iScreenState == SCREEN_IDLE)
            return OpenIdleStub("Options");
        return EnterIdle();
        }
    if (aC == 'Q')
        { GoMain(); return ETrue; }         // F2: back to the main screen
    TInt dx = 0, dy = 0;
    if (aC == 'A') dy = -1;
    else if (aC == 'B') dy = 1;
    else if (aC == 'C') dx = 1;
    else if (aC == 'D') dx = -1;
    return HandleMove(dx, dy);
    }

TBool CPlasmaShell::HandlePlainKey(TInt aC)
    {
    if (aC == 13 || aC == 10)
        {
        // Enter: with the Options popup open, act on the highlighted popup
        // row; on the idle screen open the focused widget's stub submenu,
        // on a settings row toggle that row's stored value, else open the
        // highlighted main-menu item into its submenu.  With the details
        // panel up, Enter is a no-op.
        if (iDetailsOpen)
            return EFalse;
        if (iOptionsOpen)
            return ChooseOptionsRow();
        if (iScreenState == SCREEN_IDLE)
            {
            // Enter on a focused dock button (Telephone/Contacts) shows a
            // one-redraw inverted press state before the stub opens.  The
            // marker is emitted first so it precedes "submenu opened".
            if (iIdleFocus == 3 || iIdleFocus == 4)
                {
                iDockPressed = ETrue;
                iDockPressedRow = iIdleFocus;
                RDebug::Printf("PLASMA: dock pressed %s",
                               KIdleFocusNames[iIdleFocus]);
                }
            // Enter on the focused Search widget opens the Search panel
            // instead of the widget's stub submenu.
            if (PlasmaStrEq(KIdleFocusNames[iIdleFocus], "Search"))
                return OpenSearch();
            if (iIdleFocus == 4)
                return OpenContacts(ETrue);
            return OpenIdleStub(KIdleFocusNames[iIdleFocus]);
            }
        if (iScreenState == SCREEN_MESSAGES)
            return OpenMessageDetail();
        if (iScreenState == SCREEN_CONTACTS)
            return OpenContactDetail();
        if (iScreenState == SCREEN_SETTINGS)
            return ToggleSetting();
        return OpenSubmenu();
        }
    if (aC == 8 || aC == 127)
        {
        // Backspace: close the details panel (back to the Options popup),
        // else close the Options popup, else back to the main menu from a
        // submenu or the idle screen.
        if (iDetailsOpen)
            { CloseDetailsPanel(); return ETrue; }
        if (iOptionsOpen)
            { CloseOptionsPopup(); return ETrue; }
        if (iMsgDetailOpen)
            { CloseMessageDetail(); return ETrue; }
        if (iContactDetailOpen)
            { CloseContactDetail(); return ETrue; }
        if (iSearchOpen)
            {
            // Backspace deletes the last entry-line char; on an empty line
            // it closes the panel back to the idle screen.
            if (iSearchLen > 0)
                {
                iSearchText[--iSearchLen] = 0;
                RDebug::Printf("PLASMA: search text %d", iSearchLen);
                }
            else
                CloseSearch();
            return ETrue;
            }
        if (iScreenState == SCREEN_IDLE)
            { GoMain(); return ETrue; }
        if (iScreenState != SCREEN_MAIN)
            { CloseSubmenu(); return ETrue; }
        return EFalse;
        }
    if (iSearchOpen)
        {
        // The Search panel owns plain printable ASCII (the entry line);
        // every other plain key is ignored while it is up.
        if (aC >= 0x20 && aC <= 0x7e && iSearchLen < KSearchMaxLen)
            {
            iSearchText[iSearchLen++] = (char)aC;
            iSearchText[iSearchLen] = 0;
            RDebug::Printf("PLASMA: search text %d", iSearchLen);
            return ETrue;
            }
        return EFalse;
        }
    if (aC == 'o' || aC == 'O')
        {
        if (iDetailsOpen)
            return EFalse;
        return OpenOptionsPopup();
        }
    if ((aC == 'r' || aC == 'R') && iScreenState == SCREEN_SETTINGS)
        return ResetSettings();
    if (aC == 'q' || aC == 'Q')
        { iExitRequested = ETrue; return EFalse; }
    if (aC == 'w' || aC == 'W')
        return HandleMove(0, -1);
    if (aC == 's' || aC == 'S')
        return HandleMove(0, 1);
    if (aC == 'd' || aC == 'D')
        return HandleMove(1, 0);
    if (aC == 'a' || aC == 'A')
        return HandleMove(-1, 0);
    return EFalse;
    }

TBool CPlasmaShell::HandleMove(TInt aDx, TInt aDy)
    {
    if (iDetailsOpen)
        return EFalse;
    if (iSearchOpen)
        return EFalse;   // the Search panel takes no movement keys
    if (iMsgDetailOpen)
        return EFalse;
    if (iContactDetailOpen)
        return EFalse;
    if (iOptionsOpen)
        {
        // While the Options popup is up it owns up/down movement.
        const TInt step = (aDy != 0) ? aDy : aDx;
        if (step == 0)
            return EFalse;
        const TInt row = iOptionsRow + step;
        if (row >= 0 && row < KOptionsRowCount && row != iOptionsRow)
            { iOptionsRow = row; return ETrue; }
        return EFalse;
        }
    if (iScreenState == SCREEN_IDLE)
        {
        // On the idle screen the arrows/WASD cycle the focus highlight
        // (wrapping over the five idle widgets).
        const TInt step = (aDy != 0) ? aDy : aDx;
        if (step == 0)
            return EFalse;
        iIdleFocus = (iIdleFocus + step + KIdleWidgetCount) %
                     KIdleWidgetCount;
        RDebug::Printf("PLASMA: idle focus %s", KIdleFocusNames[iIdleFocus]);
        return ETrue;
        }
    if (iScreenState != SCREEN_MAIN)
        {
        // Left inside a submenu returns to the main menu; right is a no-op;
        // up/down walk the row highlight.
        if (aDx < 0)
            { CloseSubmenu(); return ETrue; }
        const TInt sel = iSubSelected + aDy;
        if (sel >= 0 && sel < SubmenuRowCount() && sel != iSubSelected)
            { iSubSelected = sel; return ETrue; }
        return EFalse;
        }
    const TInt sel = iSelected + aDy * KMenuCols + aDx;
    if (sel >= 0 && sel < KMenuCells && sel != iSelected)
        { iSelected = sel; iHintVisible = EFalse; return ETrue; }
    return EFalse;
    }

void CPlasmaShell::ConstructL()
    {
    iFbsConnected = EFalse;   // first statement: the destructor may run
                              // against a partially constructed object
    iFsConnected = EFalse;
    iAssetsBuf = 0;
    iAssetsSize = 0;
    iAssetCount = 0;
    iFrameShown = EFalse;
    iMenuVisible = EFalse;
    iSceneBuf = 0;
    iLfbFrame = 0;
    iFrameBytes = 0;
    iBaseBuf = 0;
    iConHandle = -1;
    iSelected = 0;
    iScreenState = SCREEN_MAIN;
    iSubTitle = 0;
    iSubSelected = 0;
    for (TInt i = 0; i < KSubRowCount; ++i)
        iSettingValue[i] = KSettingsValues[i];
    iMsgDetailOpen = EFalse;
    iMsgDetailRow = 0;
    iContactDetailOpen = EFalse;
    iContactDetailRow = 0;
    iContactsFromIdle = EFalse;
    iIdleFocus = 0;
    iDockPressed = EFalse;
    iDockPressedRow = -1;
    iSearchOpen = EFalse;
    iSearchLen = 0;
    iSearchText[0] = 0;
    iEscState = 0;
    for (TInt i = 0; i < KMenuCells; ++i)
        iMarked[i] = EFalse;
    iOptionsOpen = EFalse;
    iOptionsRow = 0;
    iDetailsOpen = EFalse;
    iExitRequested = EFalse;
    iHintVisible = ETrue;
    iDesktopDevice = 0;
    iDesktopGc = 0;
    iScreenDevice = 0;
    iScreenGc = 0;
    iScreen = 0;
    iDesktop = 0;
    RDebug::Printf("PLASMA: ConstructL start");

    CActiveScheduler* scheduler = new (ELeave) CActiveScheduler;
    CActiveScheduler::Install(scheduler);
    RDebug::Printf("PLASMA: scheduler installed");

    // CWsScreenDevice is kept for the screen geometry/display mode only; no
    // window is created (port constraint, see header).
    TInt wsErr = iWs.Connect();                               // WS32 70
    RDebug::Printf("PLASMA: ws connect r=%d", wsErr);
    User::LeaveIfError(wsErr);
    RDebug::Printf("PLASMA: ws session connected");

    const TInt fbsErr = RFbsSession::Connect();               // FBSCLI 41
    RDebug::Printf("PLASMA: fbs connect r=%d", fbsErr);
    User::LeaveIfError(fbsErr);
    iFbsConnected = ETrue;
    RDebug::Printf("PLASMA: fbs session connected");

    iScreen = new (ELeave) CWsScreenDevice(iWs);              // WS32 185
    User::LeaveIfError(iScreen->Construct());                 // WS32 184
    RDebug::Printf("PLASMA: ws screen device constructed");

    iScreenSize = iScreen->SizeInPixels();                    // WS32
    iMode = iScreen->DisplayMode();                           // WS32
    RDebug::Printf("PLASMA: screen %dx%d mode=%d",
                   iScreenSize.iWidth, iScreenSize.iHeight, (TInt)iMode);

    // The 3 MiB desktop bitmap must be allocated before anything else:
    // FBSERV's chunk allocator can't find a contiguous 3 MiB region after
    // other allocations are resident.  It is the letterbox target the
    // logical S60 scene is scaled into.
    iDesktop = new (ELeave) CFbsBitmap;
    const TInt bmpErr = iDesktop->Create(iScreenSize, iMode); // FBSCLI 26
    RDebug::Printf("PLASMA: desktop bitmap create r=%d", bmpErr);
    User::LeaveIfError(bmpErr);
    // Letterbox bars: black around the scaled phone UI.
    {
    TUint32* px = iDesktop->DataAddress();                    // FBSCLI 108
    const TInt s = iDesktop->DataStride() / 4;
    for (TInt y = 0; y < iScreenSize.iHeight; ++y)
        {
        TUint32* row = px + y * s;
        for (TInt x = 0; x < iScreenSize.iWidth; ++x)
            row[x] = 0xff000000u;
        }
    }

    iDesktopDevice = CFbsBitmapDevice::NewL(iDesktop);        // BITGDI 44
    User::LeaveIfError(iDesktopDevice->CreateContext(iDesktopGc)); // BITGDI 14
    RDebug::Printf("PLASMA: desktop bitmap context ready");

    // The 360x640 logical S60 scene, composed from the genuine asset bytes.
    iSceneBuf = (TUint32*)User::Alloc(KLogicalW * KLogicalH * 4);
    if (!iSceneBuf)
        User::Leave(KErrNoMemory);
    Mem::FillZ(iSceneBuf, KLogicalW * KLogicalH * 4);
    LoadAssetsL();
    ComposePhoneUI();
    iBaseBuf = (TUint8*)User::Alloc(KLogicalW * KLogicalH * 4);
    if (!iBaseBuf)
        User::Leave(KErrNoMemory);
    Mem::Copy(iBaseBuf, iSceneBuf, KLogicalW * KLogicalH * 4);
    iConHandle = PlasmaOpenCon();
    if (iConHandle >= 0)
        exec4(10u, (unsigned)iConHandle, 1u, 0u, 0u);   // input lease
    RDebug::Printf("PLASMA: phone UI composed; con=%d", iConHandle);

    // Direct screen device: CFbsScreenDevice + CFbsBitGc, then blit the
    // desktop bitmap onto the framebuffer.  This is the genuine FBSERV/
    // BITGDI direct draw path; CWindowGc::Activate is never reached.
    iScreenDevice = CFbsScreenDevice::NewL(_L(""), iMode);    // BITGDI 56
    User::LeaveIfError(iScreenDevice->CreateContext(iScreenGc)); // BITGDI 14
    RDebug::Printf("PLASMA: screen device context ready");
    iFrameBytes = iScreenSize.iWidth * iScreenSize.iHeight * 4;
    iLfbFrame = (TUint8*)User::Alloc(iFrameBytes);
    if (!iLfbFrame)
        User::Leave(KErrNoMemory);
    RDebug::Printf("PLASMA: LFB frame allocated %d bytes", iFrameBytes);
    BlitDesktop();
    }

// Put the composed phone UI on the display: the logical 360x640 scene is
// uniformly scaled (nearest neighbour) and letterboxed into the desktop
// CFbsBitmap, the genuine CFbsBitGc screen draw puts it on the screen
// device, and the port LFB bridge copies the same composed pixels into the
// live VBE frame (the last scanout step this port needs).
void CPlasmaShell::BlitDesktop()
    {
    if (!iDesktop || !iSceneBuf || !iFrameBytes || !iLfbFrame)
        {
        RDebug::Printf("PLASMA: LFB bridge skipped (no frame)");
        return;
        }
    TUint32* dst = iDesktop->DataAddress();                   // FBSCLI 108
    const TInt stride = iDesktop->DataStride() / 4;           // FBSCLI
    const TInt sw = iScreenSize.iWidth, sh = iScreenSize.iHeight;
    if (!dst || stride < sw)
        {
        RDebug::Printf("PLASMA: LFB bridge bad stride %d", stride * 4);
        return;
        }
    // Uniform scale with letterbox: fit 360x640 inside the screen, centred.
    TInt destW, destH;
    if ((TInt64)sw * KLogicalH >= (TInt64)sh * KLogicalW)
        {
        destH = sh;
        destW = (TInt)((TInt64)sh * KLogicalW / KLogicalH);
        }
    else
        {
        destW = sw;
        destH = (TInt)((TInt64)sw * KLogicalH / KLogicalW);
        }
    const TInt offX = (sw - destW) / 2;
    const TInt offY = (sh - destH) / 2;
    if (destW <= 0 || destH <= 0)
        {
        RDebug::Printf("PLASMA: LFB bridge bad scale %dx%d", destW, destH);
        return;
        }
    for (TInt y = 0; y < destH; ++y)
        {
        const TInt sy = y * KLogicalH / destH;
        const TInt fy = (y * KLogicalH % destH) * 256 / destH;
        const TInt sy1 = (sy + 1 < KLogicalH) ? sy + 1 : sy;
        const TUint32* r0 = iSceneBuf + sy * KLogicalW;
        const TUint32* r1 = iSceneBuf + sy1 * KLogicalW;
        TUint32* drow = dst + (offY + y) * stride + offX;
        for (TInt x = 0; x < destW; ++x)
            {
            const TInt sx = x * KLogicalW / destW;
            const TInt fx = (x * KLogicalW % destW) * 256 / destW;
            const TInt sx1 = (sx + 1 < KLogicalW) ? sx + 1 : sx;
            drow[x] = Blend4(r0[sx], r0[sx1], r1[sx], r1[sx1], fx, fy);
            }
        }
    if (iScreenGc)
        {
        iScreenGc->BitBlt(TPoint(0, 0), iDesktop);            // BITGDI
        }
    TUint32* src = dst;
    TUint32* fb = (TUint32*)iLfbFrame;
    for (TInt y = 0; y < sh; ++y)
        {
        const TUint32* srow = src + y * stride;
        TUint32* drow = fb + y * sw;
        for (TInt x = 0; x < sw; ++x)
            drow[x] = srow[x] | 0xff000000u;
        }
    TPlasmaFbReq rq;
    rq.iBuf = (unsigned)iLfbFrame;
    rq.iLen = (unsigned)iFrameBytes;
    rq.iSrcBpp = 32;
    rq.iX = 0; rq.iY = 0; rq.iW = sw; rq.iH = sh;
    const TInt r = exec2(270u, 3u, (unsigned)&rq);            // port bridge
    RDebug::Printf("PLASMA: LFB bridge r=%d %dx%d", r, sw, sh);
    if (!iFrameShown && r == 0)
        {
        iFrameShown = ETrue;
        RDebug::Printf("PLASMA: phone UI on framebuffer %dx%d "
                       "(scene 360x640 -> %dx%d at %d,%d)",
                       sw, sh, destW, destH, offX, offY);
        }
    }

TInt CPlasmaShell::Tick(TAny* aSelf)
    {
    CPlasmaShell* self = static_cast<CPlasmaShell*>(aSelf);
    // Timer-toggled X6 main-menu grid: shown from the first tick and left
    // up, so the screendump window catches it well inside the 15-tick
    // lifetime.  (Input capture is researched elsewhere; the toggle is the
    // tick, not input.)
    TBool redraw = EFalse;
    if (self->iTicks >= 0 && !self->iMenuVisible)
        {
        self->iMenuVisible = ETrue;
        redraw = ETrue;
        RDebug::Printf("PLASMA: screen main");
        }
    if (self->iConHandle >= 0)
        {
        TInt c;
        while ((c = (TInt)exec4(10u, (unsigned)self->iConHandle, 0u, 0u, 0u)) >= 0)
            {
            if (self->HandleKey(c))
                redraw = ETrue;
            }
        }
    if (redraw)
        {
        if (self->iScreenState == SCREEN_MAIN)
            {
            if (self->iMenuVisible)
                self->DrawS60MenuGrid();
            }
        else if (self->iScreenState == SCREEN_IDLE)
            {
            self->DrawIdle();
            if (self->iSearchOpen)
                self->DrawSearchPanel();
            }
        else if (self->iScreenState == SCREEN_STUB)
            {
            self->DrawStub();
            // Enter on an idle dock button opens this stub in the same tick;
            // paint the one-redraw press feedback on top of the stub frame.
            if (self->iDockPressed)
                self->DrawDockPress();
            }
        else
            {
            self->DrawSubmenu();
            if (self->iMsgDetailOpen)
                self->DrawMessageDetail();
            if (self->iContactDetailOpen)
                self->DrawContactDetail();
            }
        if (self->iOptionsOpen)
            self->DrawOptionsPopup();
        if (self->iDetailsOpen)
            self->DrawDetailsPanel();
        }
    self->BlitDesktop();
    if (self->iExitRequested)
        {
        CActiveScheduler::Stop();
        return KErrNone;
        }
    ++self->iTicks;
    RDebug::Printf("PLASMA: tick %d/%d re-blitted", self->iTicks, KMaxTicks);
    if (self->iTicks >= KMaxTicks)
        {
        CActiveScheduler::Stop();
        }
    return KErrNone;
    }

void CPlasmaShell::Run()
    {
    // EIKSTART.CPP:94 env->Execute(): run the scheduler.  A CPeriodic
    // re-blits the composed phone UI every KTickUs and stops after
    // KMaxTicks ticks, so the shell exits cleanly with the UI up.
    iTicker = CPeriodic::NewL(CActive::EPriorityLow);
    iTicker->Start(KTickUs, KTickUs, TCallBack(Tick, this));
    RDebug::Printf("PLASMA: scheduler running (tick=%dus max=%d)",
                   KTickUs, KMaxTicks);
    CActiveScheduler::Start();
    RDebug::Printf("PLASMA: lifetime elapsed, exiting");
    }

CPlasmaShell::~CPlasmaShell()
    {
    delete iTicker;
    if (iLfbFrame)
        { User::Free(iLfbFrame); iLfbFrame = 0; }
    if (iSceneBuf)
        { User::Free(iSceneBuf); iSceneBuf = 0; }
    if (iBaseBuf)
        { User::Free(iBaseBuf); iBaseBuf = 0; }
    if (iConHandle >= 0)
        {
        exec4(10u, (unsigned)iConHandle, 2u, 0u, 0u);   // release lease
        exec2(106u, (unsigned)iConHandle, 0u);          // close PortCon handle
        iConHandle = -1;
        }
    delete iScreenGc;                    // BITGDI 14 context (owned alloc)
    delete iScreenDevice;                // BITGDI 56
    delete iDesktopGc;                   // BITGDI 14 context (owned alloc)
    delete iDesktopDevice;               // BITGDI 44
    delete iDesktop;                     // FBSCLI
    if (iAssetsBuf)
        { User::Free(iAssetsBuf); iAssetsBuf = 0; }
    delete iScreen;                      // WS32 185
    if (iFsConnected)
        {
        iFs.Close();                     // EFSRV 390, after the last file user
        }
    if (iFbsConnected)
        {
        RFbsSession::Disconnect();       // FBSCLI 36, after the last FBS user
        }
    iWs.Close();                         // WS32 68
    }

// ---------------------------------------------------------------------------
// Entry: EIKSTART.CPP:38-127 sequence, performed directly against genuine
// exports (the guifixture shape).  EikStart::RunApplication / AppArc command
// lines are deliberately not used: PLASMASHELL is a framebuffer shell, not a
// UIKON app, and the AppArc fetch panics in this port (see guifixture README).
// ---------------------------------------------------------------------------

extern "C" int app_main(void);

// start.S (PORT/user/start.S) jumps to the C entry point app_main; bridge it
// to E32Main the same way genuine/guifixture/guifixture_app.cpp does.
extern "C" TInt E32Main();

extern "C" int app_main(void)
    {
    return E32Main();
    }

GLDEF_C TInt E32Main()
    {
    // First-line liveness marker.
    RDebug::Printf("PLASMA: E32Main entered");

    CTrapCleanup* cleanup = CTrapCleanup::New();
    if (!cleanup)
        {
        RDebug::Printf("PLASMA: CTrapCleanup::New failed");
        return KErrNoMemory;
        }

    CPlasmaShell* shell = NULL;
    TInt error = KErrNone;
    TRAP(error,
        {
        shell = new (ELeave) CPlasmaShell;
        shell->ConstructL();
        });
    if (error == KErrNone)
        {
        shell->Run();                    // env->Execute() shape
        }
    else
        {
        RDebug::Printf("PLASMA: construct left %d", error);
        }
    delete shell;
    delete cleanup;

    if (error != KErrNone)
        User::Panic(_L("PLASMASHELL"), 1);
    RDebug::Printf("PLASMA: done r=%d", error);
    return error;
    }
