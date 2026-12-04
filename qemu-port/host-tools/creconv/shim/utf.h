// Host shim for Symbian utf.h (charconv) — UTF-7/8 <-> Unicode.
// Return semantics follow the genuine
// oss.FCL.sf.os.textandloc/charconvfw/charconv_fw/inc/utf.h: the number of
// characters not converted (0 = all converted), or EErrorIllFormedInput.
#ifndef __UTF_H_SHIM__
#define __UTF_H_SHIM__

#include "e32std.h"

class CnvUtfConverter
	{
public:
	enum TError { EErrorIllFormedInput = KErrCorrupt };

	static TInt ConvertFromUnicodeToUtf8(TDes8& aUtf8, const TDesC16& aUnicode)
		{
		TInt out = 0;
		TInt max = aUtf8.MaxLength();
		TInt n = aUnicode.Length();
		TInt i = 0;
		while (i < n)
			{
			TUint32 c = aUnicode.Ptr()[i];
			TInt len = 0;
			if (c < 0x80) len = 1;
			else if (c < 0x800) len = 2;
			else if (c >= 0xD800 && c <= 0xDBFF)
				{
				// high surrogate: needs the matching low surrogate
				if (i + 1 >= n)
					return EErrorIllFormedInput;
				TUint32 c2 = aUnicode.Ptr()[i + 1];
				if (c2 < 0xDC00 || c2 > 0xDFFF)
					return EErrorIllFormedInput;
				len = 4;
				}
			else if (c >= 0xDC00 && c <= 0xDFFF)
				return EErrorIllFormedInput; // stray low surrogate
			else
				len = 3;
			if (out + len > max)
				{
				aUtf8.SetLength(out);
				return n - i; // characters not converted
				}
			if (len == 4)
				{
				TUint32 c2 = aUnicode.Ptr()[i + 1];
				TUint32 cp = 0x10000 + ((c - 0xD800) << 10) + (c2 - 0xDC00);
				aUtf8.Ptr()[out++] = (TUint8)(0xF0 | (cp >> 18));
				aUtf8.Ptr()[out++] = (TUint8)(0x80 | ((cp >> 12) & 0x3F));
				aUtf8.Ptr()[out++] = (TUint8)(0x80 | ((cp >> 6) & 0x3F));
				aUtf8.Ptr()[out++] = (TUint8)(0x80 | (cp & 0x3F));
				i += 2;
				continue;
				}
			if (len == 1)
				aUtf8.Ptr()[out++] = (TUint8)c;
			else if (len == 2)
				{
				aUtf8.Ptr()[out++] = (TUint8)(0xC0 | (c >> 6));
				aUtf8.Ptr()[out++] = (TUint8)(0x80 | (c & 0x3F));
				}
			else
				{
				aUtf8.Ptr()[out++] = (TUint8)(0xE0 | (c >> 12));
				aUtf8.Ptr()[out++] = (TUint8)(0x80 | ((c >> 6) & 0x3F));
				aUtf8.Ptr()[out++] = (TUint8)(0x80 | (c & 0x3F));
				}
			i++;
			}
		aUtf8.SetLength(out);
		return 0;
		}

	static TInt ConvertToUnicodeFromUtf8(TDes16& aUnicode, const TDesC8& aUtf8)
		{
		TInt out = 0;
		TInt max = aUnicode.MaxLength();
		TInt n = aUtf8.Length();
		TInt i = 0;
		while (i < n)
			{
			TUint8 b = aUtf8.Ptr()[i];
			TUint32 cp;
			TInt len;
			if (b < 0x80) { cp = b; len = 1; }
			else if ((b & 0xE0) == 0xC0) { cp = b & 0x1F; len = 2; }
			else if ((b & 0xF0) == 0xE0) { cp = b & 0x0F; len = 3; }
			else if ((b & 0xF8) == 0xF0) { cp = b & 0x07; len = 4; }
			else
				return EErrorIllFormedInput;
			if (i + len > n)
				return EErrorIllFormedInput;
			for (TInt k = 1; k < len; k++)
				{
				TUint8 bb = aUtf8.Ptr()[i + k];
				if ((bb & 0xC0) != 0x80)
					return EErrorIllFormedInput;
				cp = (cp << 6) | (bb & 0x3F);
				}
			TInt outLen = (len == 4) ? 2 : 1;
			if (out + outLen > max)
				{
				aUnicode.SetLength(out);
				return n - i;
				}
			if (len == 4)
				{
				cp -= 0x10000;
				aUnicode.Ptr()[out++] = (TText)(0xD800 + (cp >> 10));
				aUnicode.Ptr()[out++] = (TText)(0xDC00 + (cp & 0x3FF));
				}
			else
				aUnicode.Ptr()[out++] = (TText)cp;
			i += len;
			}
		aUnicode.SetLength(out);
		return 0;
		}
	};

#endif // __UTF_H_SHIM__
