// hb_stubs.cpp -- fail-closed bodies for the genuinely absent Hb (Orbit)
// and XQService surfaces the unmodified casoftwareregistry sources call,
// plus the drive-info queries (no DriveInfo provider exists in this
// workspace's efsrv .def).  XQConversions::s60DescToQString is a pure data
// transformation (UTF-16 descriptor -> substitute QString), so it converts
// genuinely; everything else returns a safe empty default.
#include <e32std.h>
#include <hbtextresolversymbian.h>
#include <hbextendedlocale.h>
#include <xqconversions.h>
#include <driveinfo.h>

// --- HbTextResolverSymbian (hbtextresolversymbian.h substitute) ----------
TBool HbTextResolverSymbian::Init(const TDesC& /*aFilename*/,
        const TDesC& /*aPath*/)
    {
    return EFalse;      // no resource file exists to open
    }

HBufC* HbTextResolverSymbian::LoadLC(const TDesC& /*aStringId*/)
    {
    // Empty string on the cleanup stack (the genuine callers pop it).
    HBufC* empty = HBufC::NewLC(0);
    return empty;
    }

// --- HbExtendedLocale resource identifier --------------------------------
// Fail-closed: the localized date-format resource lives in the absent Hb
// locale runtime (the genuine avkon.rss string is quoted in the substitute
// header as documentation).  format() ignores it and returns an empty
// QString.
const char r_qtn_date_usual_with_zero[] = "";

// --- XQConversions (xqconversions.h substitute) ---------------------------
// Pure data transformation: UTF-16 descriptor -> the substitute QString's
// 8-bit storage (Latin-1 truncation; the genuine method is also lossy for
// non-Latin-1 text at this call surface).
QString XQConversions::s60DescToQString(const TDesC& aDesc)
    {
    QString result;
    const TInt len = aDesc.Length();
    for (TInt i = 0; i < len; i++)
        {
        char ch = static_cast<char>(aDesc[i] & 0xFF);
        result += QString(&ch);
        }
    return result;
    }

// --- DriveInfo (driveinfo.h substitute) -----------------------------------
namespace DriveInfo
    {
    TInt GetDefaultDrive( TDefaultDrives /*aDefaultDrive*/, TInt& aDrive )
        {
        aDrive = 0;
        return KErrNotFound;
        }
    TInt GetDefaultDrive( TDefaultDrives /*aDefaultDrive*/, TChar& aDrive )
        {
        aDrive = TChar(0);
        return KErrNotFound;
        }
    }
