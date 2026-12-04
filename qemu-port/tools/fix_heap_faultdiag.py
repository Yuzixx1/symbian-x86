#!/usr/bin/env python3
"""fix_heap_faultdiag.py — [KHEAPFAULT] instrumentation for heap_hybrid.cpp.

Phase-24 context: the port's kernel heap is a FIXED RHeapK (Direct memory
model, RHeapK::Mutate is a genuine no-op), so iGrowBy == 0 and the first time
the DL allocator runs out of top/free space, SysAlloc computes
asize = _ALIGN_UP(..., iGrowBy) == 0 and calls Map(p, 0), whose
HEAP_ASSERT(sz > 0) fires KERN-HEAP 42 (ETHeapBadCellAddress) at
heap_hybrid.cpp:1817. The assert is the honest detector and stays untouched;
this tool only ADDS diagnostics so the fault names its caller and sizes.

Injection sites (preprocessed translation unit, kernel build only — this
object is compiled solely for kernfull.elf via the shadowed Makefile rule):

1. RHybridHeap::Map — immediately before the (expanded) HEAP_ASSERT(sz > 0),
   a kernel-mode block gated on sz <= 0 that dumps the heap object state
   (iChunkSize/iMinLength/iMaxLength/iOffset/iGrowBy/iFlags/iPageSize), the
   DL allocator state (top/topSize/segment) and GetInfo() totals
   (allocBytes/allocN/freeBytes/freeN), then scans 128 words of kernel stack
   above the current ESP for return addresses (the build is -O2 with frame
   pointers omitted, so the raw scan is symbolised offline against the
   linked kernfull.elf).

2. RHybridHeap::SysAlloc — an unconditional [KHEAPFAULT] line printing the
   request size (nb), remaining top size, computed asize and grow-by before
   the Map call. In the KERNEL build SysAlloc is the only caller of Map, so
   this line names the allocation path and the requested size at the fault;
   after the Mutate fix it logs every genuine kernel-heap growth event.

Everything else in the translation unit is preserved verbatim. kernelhwsrv
is never modified in place (the mchunk.o precedent, cf. Makefile).

Usage: fix_heap_faultdiag.py <preprocessed.i>   (rewrites in place)
Fails loudly unless each anchor is found exactly once.
"""

import sys

MAP_SIG = "void* RHybridHeap::Map(void* p, TInt sz)"
MAP_ASSERT = '(void)((sz > 0)||(Kern::Printf('

SYSALLOC_BR = "char* br = (char*)Map(m->iSeg.iBase+m->iSeg.iSize, asize);"

MAP_DIAG = """\tif (sz <= 0)
\t\t{
\t\tHeapInfo hi;
\t\tmemset(&hi, 0, sizeof(hi));
\t\t(void)GetInfo(&hi);
\t\tKern::Printf("[KHEAPFAULT] Map heap=%08x sz=%d p=%08x chunkSize=%08x minLen=%08x maxLen=%08x offset=%08x growBy=%08x flags=%08x pageSize=%08x", (TInt)this, sz, (TInt)p, iChunkSize, iMinLength, iMaxLength, iOffset, iGrowBy, iFlags, iPageSize);
\t\tKern::Printf("[KHEAPFAULT] DL top=%08x topSize=%08x segBase=%08x segSize=%08x allocBytes=%08x allocN=%d freeBytes=%08x freeN=%d", (TInt)iGlobalMallocState.iTop, (TInt)iGlobalMallocState.iTopSize, (TInt)iGlobalMallocState.iSeg.iBase, (TInt)iGlobalMallocState.iSeg.iSize, hi.iAllocBytes, hi.iAllocN, hi.iFreeBytes, hi.iFreeN);
\t\t{
\t\tvolatile TUint32 kheapfault_probe = 0;
\t\tconst TUint kheapfault_esp = (TUint)(TLinAddr)&kheapfault_probe;
\t\tKern::Printf("[KHEAPFAULT] kstack esp=%08x:", kheapfault_esp);
\t\tfor (TInt kheapfault_i = 0; kheapfault_i < 128; ++kheapfault_i)
\t\t\tKern::Printf(" %08x", *(const TUint32*)(TLinAddr)(kheapfault_esp + 4u*(TUint)kheapfault_i));
\t\tKern::Printf("\\r\\n");
\t\t}
\t\t}
"""

SYSALLOC_DIAG = """\tKern::Printf("[KHEAPFAULT] SysAlloc heap=%08x nb=%08x topSize=%08x asize=%08x growBy=%08x chunkSize=%08x maxLen=%08x", (TInt)this, (TInt)nb, (TInt)m->iTopSize, (TInt)asize, iGrowBy, iChunkSize, iMaxLength);
"""


def main(path):
    with open(path) as f:
        src = f.read()

    if src.count("[KHEAPFAULT]") != 0:
        print("fix_heap_faultdiag: [KHEAPFAULT] already present in %s" % path)
        return 1

    # --- Site 1: Map() entry diagnostics before the sz>0 assert ---
    if src.count(MAP_SIG) != 1:
        print("fix_heap_faultdiag: Map signature count %d in %s"
              % (src.count(MAP_SIG), path))
        return 1
    map_pos = src.find(MAP_SIG)
    assert_pos = src.find(MAP_ASSERT, map_pos)
    if assert_pos < 0 or assert_pos - map_pos > 400:
        print("fix_heap_faultdiag: Map assert not found near signature in %s"
              % path)
        return 1
    src = src[:assert_pos] + MAP_DIAG + src[assert_pos:]

    # --- Site 2: SysAlloc growth-attempt log before its Map call ---
    if src.count(SYSALLOC_BR) != 1:
        print("fix_heap_faultdiag: SysAlloc Map-call anchor count %d in %s"
              % (src.count(SYSALLOC_BR), path))
        return 1
    br_pos = src.find(SYSALLOC_BR)
    src = src[:br_pos] + SYSALLOC_DIAG + src[br_pos:]

    with open(path, "w") as f:
        f.write(src)
    print("fix_heap_faultdiag: injected [KHEAPFAULT] diagnostics into %s"
          % path)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
