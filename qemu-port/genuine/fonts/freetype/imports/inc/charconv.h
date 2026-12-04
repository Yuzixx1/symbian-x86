// charconv.h -- SUBSTITUTE for the SDK charconv header (CHARCONV.DLL).
//
// This port stages no genuine charconv DLL, and FTRAST2.CPP's only use is
// CreateFilenameInUTF8L: convert a 16-bit filename to UTF-8 for the FreeType
// library.  The substitute declares the exact subset FTRAST2.CPP uses; the
// implementation (charset_conv_stub.cpp) performs the UTF-8 encoding itself
// over the same failure behaviour (PrepareToConvertToFromL answers EAvailable).
#ifndef CHARCONV_STUB_H__
#define CHARCONV_STUB_H__

#include <e32std.h>
#include <f32file.h>

// Character-set identifiers (SDK values; only UTF-8 is used by FTRAST2).
const TUint32 KCharacterSetIdentifierUtf8 = 0x10003D28;

class CCnvCharacterSetConverter : public CBase
	{
public:
	enum TAvailability { ENotAvailable, EMaybeAvailable, EAvailable };
	enum TConversionFlag { EDefaultConversion = 0 };

	static IMPORT_C CCnvCharacterSetConverter* NewL();
	static IMPORT_C CCnvCharacterSetConverter* NewLC();

	IMPORT_C TAvailability PrepareToConvertToOrFromL(TUint32 aCharacterSet,
			RFs& aFs);
	IMPORT_C TInt ConvertFromUnicode(TDes8& aForeign,
			const TDesC16& aUnicode) const;
	};

#endif // CHARCONV_STUB_H__
