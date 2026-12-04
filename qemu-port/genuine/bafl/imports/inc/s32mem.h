// s32mem.h -- SUBSTITUTE header for the SDK header of the same name, for the
// GENUINE BAFL.DLL build only (genuine/bafl/).  ESTOR is not in this tree, so
// the memory-backed stream classes live here as declarations only; bodies are
// link-only stubs in ../estor_stub.cpp (every transfer leaves KErrNotSupported
// rather than silently returning garbage -- see estor_stub.cpp).
//
// The descriptor streams (RDesReadStream/RDesWriteStream) are declared by the
// s32strm.h substitute this tree shares the layout of.
#ifndef __S32MEM_H_BAFL_STUB__
#define __S32MEM_H_BAFL_STUB__

#include <s32std.h>
#include <s32strm.h>

#endif
