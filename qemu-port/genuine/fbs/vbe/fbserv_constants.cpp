// fbserv_constants.cpp -- FBSERV's ROM-patchable constants and the virtual
// bitmap-pile size, given this port's address space.
//
// NOT Symbian source.  Replaces upstream `sfbs/patchableconstants.cpp` in the
// FBSERV build, and supplies CChunkPile::VirtualSize() in place of FBSCLI.DLL's
// copy.  Both are integrator values, not logic changes:
//
//  * KFbServSharedHeapMaxSize / KFbServLargeChunk*VirtualSize are `@SYMPatchable`
//    (fbs/fontandbitmapserver/sfbs/patchableconstants.cpp:26-88): a ROM build
//    rewrites them per device with `patchdata`, precisely because a device's
//    user virtual address space may not hold the defaults.  EUSER's
//    UserHeap::ChunkHeap doubles the maximum for the hybrid heap
//    (kernel/eka/common/heap_hybrid.cpp:2957-2966), so the genuine 64 MB default
//    asks for a 128 MB chunk.
//
//  * This port's user address space cannot.  Measured with the boot stub that
//    preceded this file (FBSERV's own chunk shapes, genuine EUSER calls):
//      HAL EMemoryRAM                      = 0x04000000 (64 MB)
//      chunk heap, max 0x0200000/0x04000000 -> NULL   (128 MB chunk refused)
//      chunk heap, max 0x02000000           -> OK     ( 64 MB chunk)
//      disconnected 0x08000000              -> KErrNoMemory (-4)
//      disconnected 0x04000000              -> OK
//      heap(16 MB max) + pile(32 MB) together -> both OK   (64 MB total)
//      heap(32 MB max) + pile(32 MB) together -> pile KErrNoMemory
//    i.e. one FBSERV process can hold ~64 MB of chunk VA, not 384 MB.
//
// A NULL heap from UserHeap::ChunkHeap makes CFbTop::ConstructL leave before
// iHeap is assigned, and the genuine destructor (FBSTOP.CPP:53) calls
// iHeap->Check() unconditionally -- a #PF at EUSER RAllocator::Check with
// this==0.  Sizing the heap to what the port grants is the fix.
#include <e32std.h>
#include <hal.h>
#include "UTILS.H"                  // CChunkPile (genuine FBSCLI class)

// The port's shared heap: 8 MB maximum, i.e. a 16 MB hybrid chunk.
// FBSERV's bitmap clients allocate from this heap.
//
// Measured on a fresh kernel boot (exec107): with the maximum at 16 MB this
// heap commits a 32 MB FbsShared chunk, and FbsLarge adds another 16 MB, so
// FBSERV alone held 0x2000000 + 0x1000000 = 48 MB of the 96 MB user pool.  The
// next processes to need a heap -- CenRep and ECOM -- then both failed
// `ChunkCreate $HEAP max=400000` with KErrNoMemory (-4).  8 MB (a 16 MB
// hybrid chunk) leaves FBSERV at 32 MB and gives those servers their heaps.
EXPORT_C extern const TInt KFbServSharedHeapMaxSize = 0x00800000;

// Unchanged from upstream: no writable-data paging mode override.  The port has
// no pageable chunk support to ask for (see the TChunkHeapCreateInfo paging
// tests in ConstructL's probe history).
EXPORT_C extern const TInt KFbServWritableDataPagingMode = 0x00;

// Unchanged from upstream: 0.5 MB glyph atlas.
EXPORT_C extern const TInt KFbServGlyphAtlasCacheLimit = 0x00080000;

// CChunkPile (PILE.CPP, compiled into this image -- see ../build_fbs.py) reads
// five @SYMPatchable constants from patchableconstantscli:
//   VirtualSize = Min(Max(KFbServLargeChunkMinVirtualSize,
//                          EMemoryRAM << KFbServLargeChunkSizeShifter),
//                     KFbServLargeChunkMaxVirtualSize)
// plus KFbServLargeChunkGrowByShifter and KFbServLargeChunkMinPhysicalSize in
// the alloc paths.  They MUST be defined here, not imported from FBSCLI.DLL:
// the port's import machinery binds every import slot to a *code* export
// address, so a data import reads its thunk's bytes as the constant's value
// (observed: KFbServLargeChunkMinPhysicalSize read as 0x8504ff25, and in the
// bisect build the "size > 0" assert failed outright -- FBSERV panic reason 13
// at PILE.CPP:59).  Genuine defaults below, except the two virtual-size
// values, which are the port-measured pair:
//   heap (16 MB max) + pile (32 MB virtual) together -> both OK  (64 MB VA)
//   heap (32 MB max) + pile (32 MB virtual)          -> pile KErrNoMemory
// i.e. one FBSERV process can hold ~64 MB of chunk VA, not 384 MB.  Genuine
// defaults (0x04000000 / 0x10000000) ask for a 256 MB virtual pile, which this
// port's address space refuses (KErrNoMemory, measured above).  Larger bitmaps
// fail with KErrNoMemory in the pile, the same path a full pile takes.
// Port-measured boot sizing: with the shared heap at a 32 MB hybrid chunk,
// even a 32 MB pile deadlocked iLargeBitmapChunk.Create at KErrNoMemory under
// the heavier boot chain -- the direct memory model (mchunk.cpp:46-88)
// commits and memsets the pile's FULL virtual size contiguously out of the
// 96 MB user pool, and <32 MB was left free at that point.  16 MB was the
// measured pair that survived alongside the 32 MB heap; genuine @SYMPatchable
// OEM tuning at the cost of smaller maximum bitmap capacity.
//
// Re-measured on a fresh kernel boot (exec107): the 32 MB heap + 16 MB pile
// pair is 48 MB of the 96 MB pool, and the user pool then could not serve the
// next heaps at all -- CenRep and ECOM both failed `ChunkCreate $HEAP
// max=400000` with KErrNoMemory (-4).  Shrinking BOTH the heap (above) and the
// pile to 8 MB (a 16 MB hybrid chunk / 16 MB pile, 32 MB of the pool total)
// restores headroom for the servers that boot behind FBSERV.
EXPORT_C extern const TInt KFbServLargeChunkGrowByShifter = 1;
EXPORT_C extern const TInt KFbServLargeChunkMinPhysicalSize = 0x4000;
EXPORT_C extern const TInt KFbServLargeChunkSizeShifter = 2;
EXPORT_C extern const TInt KFbServLargeChunkMinVirtualSize = 0x00800000;
EXPORT_C extern const TInt KFbServLargeChunkMaxVirtualSize = 0x00800000;
