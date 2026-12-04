// Host shim for Symbian e32debug.h — RDebug printing (host shim: stderr)
#ifndef __E32DEBUG_H_SHIM__
#define __E32DEBUG_H_SHIM__

#include <cstdarg>
#include <cstdio>

#include "e32std.h"

class RDebug
	{
public:
	static void Print(const TDesC16& aFmt, ...)
		{
		char fmt[512];
		TInt n = aFmt.Length();
		if (n > 511) n = 511;
		for (TInt i = 0; i < n; i++)
			fmt[i] = (char)aFmt.Ptr()[i];
		fmt[n] = 0;
		va_list args;
		va_start(args, aFmt);
		vfprintf(stderr, fmt, args);
		va_end(args);
		fprintf(stderr, "\n");
		}
	static void Print(const TDesC8& aFmt, ...)
		{
		char fmt[512];
		TInt n = aFmt.Length();
		if (n > 511) n = 511;
		memcpy(fmt, aFmt.Ptr(), (size_t)n);
		fmt[n] = 0;
		va_list args;
		va_start(args, aFmt);
		vfprintf(stderr, fmt, args);
		va_end(args);
		fprintf(stderr, "\n");
		}
	};

#endif // __E32DEBUG_H_SHIM__
