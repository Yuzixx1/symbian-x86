#!/usr/bin/env python3
"""fix_mutils_mutate.py — build-glue repair: implement RHeapK::Mutate (Direct).

Upstream gap (SymbianSource, untested path — x86/Direct never shipped):
K::InitialiseMicrokernel genuinely calls `kheap->Mutate(kheap_offset,
kpinfo.iHeapSizeMax)` (kernel/eka/kernel/sinit.cpp:294) to convert the fixed
kernel heap into a growable chunk heap, but the Direct memory model's
RHeapK::Mutate (memmodel/epoc/direct/mutils.cpp) is a NO-OP. The kernel heap
therefore stays fixed (iGrowBy == 0, EFixedSize), and the first time the DL
allocator runs out of top/free space, SysAlloc computes
asize = _ALIGN_UP(nb - iTopSize + SYS_ALLOC_PADDING, iGrowBy) == 0 and calls
Map(p, 0), whose HEAP_ASSERT(sz > 0) fires KERN-HEAP 42
(ETHeapBadCellAddress, heap_hybrid.cpp:1817) — kernel-heap exhaustion
reported as a heap-corruption fault instead of growing or failing cleanly.
(The Emul memory model implements Mutate for exactly this layout:
memmodel/emul/win32/minit.cpp RHeapK::Mutate.)

Repair: in the preprocessed translation unit, replace the no-op body with the
genuine Emul implementation verbatim:
    iMinLength += aOffset;
    iMaxLength = aMaxLength + aOffset;
    iOffset = aOffset;
    iChunkHandle = (TInt)K::HeapInfo.iChunk;
    iPageSize = M::PageSizeInBytes();
    iGrowBy = iPageSize;
    iFlags &= ~(RAllocator::ESingleThreaded|RAllocator::EFixedSize);
The port's geometry was built for this: the ROM header declares
iHeapSizeMax = 0x100000 (qemu_variant_rom.cpp), the SvHeap chunk boots at
"addr 01000000, init size 00054000 max size 00114000" (kheap_offset 0x14000),
K::HeapInfo.iChunk is set by the genuine Direct M::InitSvHeapChunk
(minit.cpp:95), DMemModelChunk::Adjust validates and (via
tools/fix_mchunk_adjust.py) records growth, K::IsInKernelHeap uses the chunk
range so it already covers the growth window, and boot/link.ld pins
.residents at 0x1114000 — exactly the chunk maximum — so growth can never
reach the resident images.

Everything else in the translation unit is preserved verbatim. kernelhwsrv
is never modified in place (the mchunk.o precedent, cf. Makefile).

Usage: fix_mutils_mutate.py <preprocessed.i>   (rewrites in place)
Fails loudly unless the no-op body is found exactly once.
"""

import sys

SIG = "void RHeapK::Mutate(TInt aOffset, TInt aMaxLength)"
NOP_BODY = "(void)aOffset;\n (void)aMaxLength;"

EMUL_BODY = """\t{
\tiMinLength += aOffset;
\tiMaxLength = aMaxLength + aOffset;
\tiOffset = aOffset;
\tiChunkHandle = (TInt)K::HeapInfo.iChunk;
\tiPageSize = M::PageSizeInBytes();
\tiGrowBy = iPageSize;
\tiFlags &= ~(RAllocator::ESingleThreaded|RAllocator::EFixedSize);
\t}
"""


def main(path):
    with open(path) as f:
        src = f.read()

    if src.count("RHeapK::Mutate(TInt aOffset, TInt aMaxLength)") != 1:
        print("fix_mutils_mutate: Mutate signature count %d in %s"
              % (src.count(SIG), path))
        return 1
    if NOP_BODY not in src:
        print("fix_mutils_mutate: no-op body not found in %s" % path)
        return 1

    start = src.find(SIG)
    brace = src.find("{", start)
    end = src.find("}", brace)
    if brace < 0 or end < 0 or src[start:end + 1].count("RHeapK::Mutate") != 1:
        print("fix_mutils_mutate: could not span no-op body in %s" % path)
        return 1

    src = src[:start] + SIG + "\n" + EMUL_BODY + src[end + 1:]

    with open(path, "w") as f:
        f.write(src)
    print("fix_mutils_mutate: replaced no-op Mutate with the genuine Emul "
          "implementation in %s" % path)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
