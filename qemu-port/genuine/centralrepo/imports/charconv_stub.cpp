// charconv_stub.cpp -- the one charconv entry the genuine sources call:
// CnvUtfConverter::ConvertFromUnicodeToUtf8 (common/src/inifile.cpp writes
// repository values back out as UTF-8).  PORT GLUE, not upstream source:
// this is a genuine UTF-8 encoder, not the full charconv library.
#include <e32std.h>
#include <utf.h>

TInt CnvUtfConverter::ConvertFromUnicodeToUtf8(TDes8& aUtf8,
                                               const TDesC16& aUnicode)
	{
	TInt out = 0;
	for (TInt i = 0; i < aUnicode.Length(); ++i)
		{
		TUint ch = (TUint16)aUnicode[i];
		if (ch < 0x80)
			{
			if (out >= aUtf8.MaxLength())
				return KErrNoMemory;
			aUtf8.Append((TUint8)ch);
			out++;
			}
		else if (ch < 0x800)
			{
			if (out + 2 > aUtf8.MaxLength())
				return KErrNoMemory;
			aUtf8.Append((TUint8)(0xC0 | (ch >> 6)));
			aUtf8.Append((TUint8)(0x80 | (ch & 0x3F)));
			out += 2;
			}
		else
			{
			if (out + 3 > aUtf8.MaxLength())
				return KErrNoMemory;
			aUtf8.Append((TUint8)(0xE0 | (ch >> 12)));
			aUtf8.Append((TUint8)(0x80 | ((ch >> 6) & 0x3F)));
			aUtf8.Append((TUint8)(0x80 | (ch & 0x3F)));
			out += 3;
			}
		}
	return out;	// number of 8-bit elements written, like the genuine API
	}
