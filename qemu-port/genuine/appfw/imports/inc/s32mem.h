// s32mem.h -- SUBSTITUTE for the SDK memory-stream header.  PORT GLUE.
//
// ESTOR (which owns the memory and buffer streams) is absent from this tree;
// aplapplist.cpp includes <s32mem.h> for RBufWriteStream, which the substitute
// s32buf.h declares.  The SDK's s32mem.h is a thin umbrella over the same
// declarations, so this one forwards.
#ifndef __S32MEM_H_STUB__
#define __S32MEM_H_STUB__

#include <s32strm.h>
#include <s32buf.h>

/** Read stream over a caller-supplied memory block. */
class RMemReadStream : public RReadStream
	{
public:
	IMPORT_C RMemReadStream();
	IMPORT_C RMemReadStream(const TAny* aPtr,TInt aLength);
	IMPORT_C void OpenL(const TAny* aPtr,TInt aLength);
	IMPORT_C void Close();
	};

/** Write stream over a caller-supplied memory block. */
class RMemWriteStream : public RWriteStream
	{
public:
	IMPORT_C RMemWriteStream();
	IMPORT_C RMemWriteStream(TAny* aPtr,TInt aMaxLength);
	IMPORT_C void OpenL(TAny* aPtr,TInt aMaxLength);
	IMPORT_C void Close();
	IMPORT_C void CommitL();
	};

#endif // __S32MEM_H_STUB__
