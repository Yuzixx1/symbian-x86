// pd.cpp — port-side 4K page-table ownership + per-page U/S (OS-CORE upgrade).
//
// kernelhwsrv/ is READ-ONLY. The boot PD (mmu/mmu_gas.S) is now a real 4K
// directory: PDE[0..31] point at STATIC 4K identity page tables covering the
// low 128 MiB (all of QEMU's 128 MiB RAM); PDE[32..1023] are 4M identity
// fallback PDEs (U/S=0) for high MMIO/APIC. A fixed, 4K-aligned BSS pool holds
// 16 per-process PDs; they point at the SAME shared PTs, so U/S is a global
// per-page policy (documented remainder: no private PTs => no per-process AS).
//
// U/S policy: PTEs start U/S=1 (old flat low-RAM behaviour, no regression);
// PdInit() clears U/S on known kernel-only pages (kernel text/rodata except the
// trampoline page, the kernel stack+heap zone 0x1010000..0x1054000, the page
// pool and
// the boot PD/TSS pages). E32Run's PdMapUser() re-asserts U/S=1 on user ranges.

#include <e32err.h>
#include <kernel/kern_priv.h>
#include <kernel/kernel.h>
// [MAGIC-CHAIN] DX86PlatThread (the direct x86 memory model's thread class,
// whose iMagicExcHandler the exception-immune memory helpers arm) and the
// TMagicExcHandler type.
#include <x86_mem.h>
#include "pd.h"

// Genuine exception vector table (vectors.cia; non-const despite the comment).
extern "C" void (*TheExcVectors[64])();
extern "C" TUint qemu_cpu_features;
extern "C" TUint32 qemu_page_dir[1024];
extern "C" TUint32 qemu_page_tables[32 * 1024];
extern "C" TUint8 qemu_tss[];
extern "C" void Mmu_Status(void);   // EAX=CR0 EDX=CR3 ECX=CR4 (asm)
namespace QemuUart { void Puts(const char* aS); void PutHex(unsigned aV); }

namespace
    {
    const TInt  KMaxPdProcs = 16;
    const TUint KPdEntries  = 1024;   // 4 KiB / 4 bytes
    const TUint KNumPt      = 32;     // 32 x 4 KiB PT = low 128 MiB
    const TUint KPdePtLimit = 32;     // PDE index where 4M fallback begins
    const TUint K4K         = 4096;

    struct TProcPd
        {
        DProcess* iProc;
        TUint     iPdPhys;   // CR3 value; 0 marks a free row
        TUint     iCodeRun, iCodeLen;
        TUint     iDataRun, iDataLen;
        TUint     iStackRun, iStackLen;
        };

    static TProcPd sProcs[KMaxPdProcs];
    static TUint32 sPdPages[KMaxPdProcs][KPdEntries]
        __attribute__((aligned(4096)));
    static TBool sPdInitialised = EFalse;

    // Fill one process PD: 4K PT PDEs for low RAM, 4M identity PDEs (U/S=0,
    // PS|G) for high MMIO. G is only valid when CR4.PGE was enabled by
    // Mmu_Enable (which checks the same CPUID feature bit).
    void FillPd(TUint32* aPd)
        {
        const TUint g = (qemu_cpu_features & 0x2000u) ? 0x100u : 0u;
        for (TUint n = 0; n < KPdEntries; ++n)
            {
            if (n < KPdePtLimit)
                aPd[n] = ((TUint)&qemu_page_tables[n * KPdEntries]) | 0x07u;
            else
                aPd[n] = (n << 22) | 0x83u | g;
            }
        }

    // Set or clear the U/S bit on every 4K page in [aVirt,aVirt+aSize).
    // Ranges outside the shared-PT window fall back to flipping the U/S bit
    // of the coarse 4M identity PDE in the boot PD and every process PD.
    void SetUsRange(TUint aVirt, TUint aSize, TBool aUser)
        {
        if (!aSize)
            return;
        TUint end = aVirt + aSize;
        if (end < aVirt)                 // overflow: clamp to 4G
            end = 0xFFFFFFFFu;
        for (TUint p = (aVirt & ~(K4K - 1)); p < end; p += K4K)
            {
            TUint pdi = p >> 22;
            if (pdi < KPdePtLimit)
                {
                TUint32* pt = &qemu_page_tables[pdi * KPdEntries];
                TUint pti = (p >> 12) & (KPdEntries - 1);
                if (!(pt[pti] & 1u))     // not present: nothing to protect
                    continue;
                if (aUser) pt[pti] |= 0x04u;
                else       pt[pti] &= ~0x04u;
                }
            else
                {
                // Coarse fallback: one PDE covers a whole 4M region.
                TUint32 mask = aUser ? 0x04u : ~0x04u;
                if (aUser) qemu_page_dir[pdi] |= mask;
                else       qemu_page_dir[pdi] &= mask;
                for (TInt i = 0; i < KMaxPdProcs; ++i)
                    if (sProcs[i].iProc && sProcs[i].iPdPhys)
                        {
                        TUint32* pd = (TUint32*)sProcs[i].iPdPhys;
                        if (aUser) pd[pdi] |= mask;
                        else       pd[pdi] &= mask;
                        }
                }
            }
        // Flush non-global TLB entries so the new U/S bits take effect at once.
        TUint cr3;
        asm volatile("mov %0, cr3" : "=r"(cr3));
        asm volatile("mov cr3, %0" : : "r"(cr3) : "memory");
        }

    // Count supervisor-only PTEs in the 32 shared PTs (serial proof).
    TUint CountSupervisorPtes()
        {
        TUint n = 0;
        for (TUint i = 0; i < KPdePtLimit * KPdEntries; ++i)
            if ((qemu_page_tables[i] & 1u) && !(qemu_page_tables[i] & 0x04u))
                ++n;
        return n;
        }

    // Lock the kernel-only regions down to U/S=0. The trampoline page at
    // 0x18c000 (sTrampExit/sTrampPutc in .rodata) is deliberately EXCLUDED:
    // ring 3 calls those stubs. The EUSER.DLL code lives in kernel .bss
    // (0x2f3840..0x373840) and is also left U/S=1.
    void LockKernelPages()
        {
        // [E2-PAGE0] Experiment (docs/ZERO_PAGE_HAZARD_ANALYSIS.md §4, ladder
        // rung E2): demote EXACTLY ONE page -- linear 0x0..0xFFF -- to
        // supervisor-only, so a ring-3 null dereference faults with
        // cr2<0x1000 (loud [E1-PAGE0] banner) instead of silently reading
        // IVT/stack garbage through the null object. NEVER a range: PT 0
        // also maps the VGA hole (0xA0000) and the text buffer (0xB8000)
        // the console depends on, and the 0x9000 handoff page is page 9.
        // Revert = delete this one line.
        SetUsRange(0x0u, 0x1000u, EFalse);
        SetUsRange(0x100000u, 0x18c000u - 0x100000u, EFalse); // kernel text+rodata
        // SvHeap demotion REMOVED.  Demoting the whole SvHeap window
        // [0x1000000,0x1114000) to U/S=0 faulted genuine ring-3 code that
        // dereferences absolute low addresses inside it: first-pixel boot
        // died with "PD: #PF pid=24 cr2=0x01030c9c err=0x05" (user read of a
        // present supervisor-only page at SvHeap offset 0x30c9c, inside the
        // committed init region) when WSERV constructed the client screen
        // device after GUIFIXTURE connected.  See
        // Docs/S60_LAUNCH_BLOCKERS.md:230-235.  The window stays U/S=1.
        SetUsRange((TUint)qemu_page_tables, KPdePtLimit * K4K, EFalse);
        SetUsRange((TUint)&qemu_page_dir[0], K4K, EFalse);
        SetUsRange((TUint)qemu_tss, K4K, EFalse);
        }
    }

TBool PdAvail()
    {
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        if (!sProcs[i].iProc)
            return ETrue;
    return EFalse;
    }

TInt PdCreate(DProcess* aProc, TUint aCodeRun, TUint aCodeLen,
              TUint aDataRun, TUint aDataLen,
              TUint aStackRun, TUint aStackLen)
    {
    if (!aProc)
        return KErrArgument;
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        {
        if (sProcs[i].iProc)
            continue;
        TUint32* pd = sPdPages[i];
        FillPd(pd);
        TProcPd& r = sProcs[i];
        r.iProc = aProc;
        r.iPdPhys = (TUint)pd;
        r.iCodeRun = aCodeRun;  r.iCodeLen = aCodeLen;
        r.iDataRun = aDataRun;  r.iDataLen = aDataLen;
        r.iStackRun = aStackRun; r.iStackLen = aStackLen;
        // Re-assert U/S=1 on the exact user ranges (4K granularity).
        PdMapUser(aProc, aCodeRun, aCodeRun, aCodeLen);
        PdMapUser(aProc, aDataRun, aDataRun, aDataLen);
        if (aStackRun && aStackLen)
            PdMapUser(aProc, aStackRun, aStackRun, aStackLen);
        KPrintf("PD: create proc=%x CR3=%x PDE[0]=%x PDE[8]=%x (4K PTs, not 4M)\r\n",
                (TUint)aProc, (TUint)pd, pd[0], pd[8]);
        return KErrNone;
        }
    return KErrOverflow;
    }

TUint PdPhys(DProcess* aProc)
    {
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        if (sProcs[i].iProc == aProc)
            return sProcs[i].iPdPhys;
    return 0;
    }

void PdDestroy(DProcess* aProc)
    {
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        {
        if (sProcs[i].iProc != aProc)
            continue;
        TProcPd& r = sProcs[i];
        // Zero the PD unless it is still live in CR3 (E32Reap can run with a
        // dying process's PD loaded — emptying it there would fault instantly).
        if (r.iPdPhys && PdCurrent() != r.iPdPhys)
            {
            TUint32* pd = (TUint32*)r.iPdPhys;
            for (TUint n = 0; n < KPdEntries; ++n)
                pd[n] = 0;
            }
        r.iProc = 0;
        r.iPdPhys = 0;
        r.iCodeRun = r.iCodeLen = 0;
        r.iDataRun = r.iDataLen = 0;
        r.iStackRun = r.iStackLen = 0;
        return;
        }
    }

// --- CR3 switching + #PF containment ---------------------------------------

// Naked switch hook. Genuine ncsched.cia calls iProcessHandler with EBX = new
// NThread, EDI = scheduler; the handler must preserve EBX/EDI/ESI and return
// via ret. We reload CR3 from NThread.iAddressSpace (0 == keep current PD).
extern "C" __attribute__((naked)) void PdProcessSwitch()
    {
    asm("mov eax, [ebx + %c0]\n\t"
        "test eax, eax\n\t"
        "jz 1f\n\t"
        "mov cr3, eax\n\t"
        "1:\n\t"
        "ret\n\t"
        : : "i"((TUint)_FOFF(NThread, iAddressSpace)));
    }

// Naked #PF stub, installed as TheExcVectors[14] before X86::Init1Interrupts
// builds the IDT. CPU pushes: [esp]=error, +4=EIP, +8=CS, +12=EFLAGS,
// (+16=ESP, +20=SS on CPL change). U/S error bit (bit 2) selects policy.
//
// [MAGIC-CHAIN] If the faulting thread currently has a magic exception
// handler armed (DX86PlatThread::iMagicExcHandler != 0), the fault happened
// inside the kernel's exception-immune memory helpers -- Kern::SafeRead /
// Kern::KUSafeWrite / K::USafeWrite / K::USafeRead (kernel/x86/csched.cia)
// -- whose CONTRACT is that a fault at the magic instruction is caught by
// the handler, the helper returns the fault address, and execution resumes
// (sutils.cpp TClientRequest::CallbackFunc and sipc.cpp RMessageK::
// CallbackFunc depend on this to write completions and descriptor
// writebacks into user memory without ever faulting the kernel).  The
// genuine #PF vector dispatches the magic handler before anything else;
// this port's stub never consulted it, so ANY page fault inside those
// helpers escalated to PdPageFaultC's dispositions (user fault ->
// PanicKernExec, kernel fault -> Kern::Fault("PD-KernelPF")) instead of
// being caught -- a genuine kernel invariant the port had dropped.  The
// stub therefore first checks the armed-handler condition on the RAW CPU
// frame (before any push) and chains to the saved genuine vector, whose
// own EIP/vector validation then either redirects into the magic handler
// (the helper's expected path) or applies the genuine disposition.  When
// no magic handler is armed -- every normal fault, i.e. all the port's
// diagnostic scenarios -- behavior is exactly as before.
extern "C" void (*PdVec14Orig)();   // genuine TheExcVectors[14] at PdInit time

extern "C" void PdPageFaultC(TUint aCr2, TUint aErr, TUint aEip,
                             TUint aUserEsp,
                             TUint aFaultEax, TUint aFaultEdx);

// [REGSAVE] The faulting EAX/EDX are stashed into kernel statics BEFORE
// the magic-handler check clobbers them (EAX=the current DThread*, EDX=the
// iNThread offset); the diagnostic path passes the stashed values through
// to PdPageFaultC.  The magic-chain path is byte-identical to the original
// stub: no stack change before the jump, same register state (an earlier
// attempt that pushed the pair before the check shifted the stack and the
// guest's WSERV startup regressed to EWsPanicFailedToInitialise, so the
// rule is: nothing touches the stack until the diagnostic path).
static TUint32 sPdFaultEax = 0;
static TUint32 sPdFaultEdx = 0;

extern "C" __attribute__((naked)) void PdPageFaultStub()
    {
    // CPU frame on entry: [esp]=err, +4=eip, +8=cs, +12=eflags, +16=uesp, +20=ss.
    // [MAGIC-CHAIN] Faulting thread has a magic exception handler armed?
    // (The DThread* is recovered from the NThread* exactly the way
    // kernel/x86/csched.cia's USafeWrite does it.)
    asm("cld\n\t"
        "mov dword ptr [%a0], eax\n\t" : : "i"(&sPdFaultEax));
    asm("mov dword ptr [%a0], edx\n\t" : : "i"(&sPdFaultEdx));
    asm("mov eax, [%a0]\n\t" : : "i"(&TheScheduler.iCurrentThread));
    asm("test eax, eax\n\t");
    asm("jz 3f\n\t");
    asm("xor edx, edx\n\t");
    asm("lea edx, [edx+%0]\n\t" : : "i"((TUint)_FOFF(DThread, iNThread)));
    asm("sub eax, edx\n\t");
    asm("cmp dword ptr [eax+%0], 0\n\t" : : "i"((TUint)_FOFF(DX86PlatThread, iMagicExcHandler)));
    asm("jne 2f\n\t");
    asm("3:\n\t");
    // --- port diagnostic path (unchanged behavior) ---
    asm("push ds\n\t"
        "push es\n\t"
        "push eax\n\t"
        "push edx\n\t"
        "push ecx\n\t"
        "mov eax, cr2\n\t"
        "mov edx, [esp+20]\n\t"   // page-fault error code
        "mov ecx, [esp+24]\n\t"
        "mov esi, [esp+36]\n\t"
        "push eax\n\t"            // keep CR2 across segment setup
        "mov ax, ss\n\t"          // kernel data segments for the C++ helper
        "mov ds, ax\n\t"
        "mov es, ax\n\t"
        "pop eax\n\t"
        "push dword ptr [%a0]\n\t"     // arg6: FAULTING EDX (REGSAVE)
        "push dword ptr [%a1]\n\t"     // arg5: FAULTING EAX (REGSAVE)
        "push esi\n\t"            // arg4: user ESP
        "push ecx\n\t"            // arg3: EIP
        "push edx\n\t"            // arg2: error code
        "push eax\n\t"            // arg1: CR2
        "call PdPageFaultC\n\t"
        "add esp, 24\n\t"
        "pop edx\n\t"
        "pop ecx\n\t"
        "pop eax\n\t"
        "pop es\n\t"
        "pop ds\n\t"
        "iretd\n\t"
        : : "i"(&sPdFaultEdx), "i"(&sPdFaultEax));
    // --- genuine-vector chain: magic handler armed, raw CPU frame intact ---
    asm("2:\n\t"
        "jmp dword ptr [PdVec14Orig]\n\t");
    }

// --- #UD diagnostic hook ----------------------------------------------------
// Naked #UD stub, installed as TheExcVectors[6] beside the #PF hook in PdInit().
// #UD pushes NO error code, so the CPU frame is [esp]=EIP, +4=CS, +8=EFLAGS and,
// on a CPL3 fault, +12=ESP3, +16=SS3. The stub reports the frame through
// PdInvalidOpcodeC and then re-enters the genuine vector saved by PdInit(), so
// a diagnostic run behaves exactly like an un-instrumented one: the kernel's
// own "Exc 06" report and its exception disposition are unchanged.
extern "C" void (*PdVec6Orig)();
extern "C" void PdInvalidOpcodeC(TUint aEip, TUint aCs, TUint aUserEsp,
                                 TUint aKEsp);

extern "C" __attribute__((naked)) void PdInvalidOpcodeStub()
    {
    // Each push is 4 bytes (segments included), so after the six pushes below
    // the CPU frame sits at EIP [esp+24], CS [esp+28], EFLAGS [esp+32],
    // ESP3 [esp+36], SS3 [esp+40].  For a ring-0 fault the CPU frame stops at
    // EFLAGS and [esp+36] is the interrupted kernel ESP itself (the last used
    // stack slot at fault time), so its ADDRESS is passed as arg4 for the
    // kernel-stack dump; for a CPL3 fault that address is the kernel-side
    // frame area and arg4 is unused.
    asm("cld\n\t"
        "push ds\n\t"
        "push es\n\t"
        "push eax\n\t"
        "push ecx\n\t"
        "push edx\n\t"
        "push esi\n\t"
        "mov ax, ss\n\t"          // kernel data segments for the C++ helper
        "mov ds, ax\n\t"
        "mov es, ax\n\t"
        "mov ecx, [esp+24]\n\t"   // EIP
        "mov edx, [esp+28]\n\t"   // CS
        "mov esi, [esp+36]\n\t"   // ESP3 (meaningful only when CS.RPL == 3)
        "lea ebp, [esp+36]\n\t"   // &interrupted ESP slot (arg4)
        "push ebp\n\t"            // arg4: interrupted stack address
        "push esi\n\t"            // arg3: user ESP
        "push edx\n\t"            // arg2: CS
        "push ecx\n\t"            // arg1: EIP
        "call PdInvalidOpcodeC\n\t"
        "add esp, 16\n\t"
        "pop esi\n\t"
        "pop edx\n\t"
        "pop ecx\n\t"
        "pop eax\n\t"
        "pop es\n\t"
        "pop ds\n\t"
        "jmp dword ptr [PdVec6Orig]\n\t");
    }

// Genuine #UD vector (TheExcVectors[6]) as it stood before PdInit() replaced
// it. The stub above jumps through this, so instrumentation never changes the
// fault's disposition.
extern "C" { void (*PdVec6Orig)() = 0; }

// [MAGIC-CHAIN] Genuine #PF vector (TheExcVectors[14]) as it stood before
// PdInit() replaced it; PdPageFaultStub chains to it whenever the faulting
// thread has a magic exception handler armed (see the stub's comment).
extern "C" { void (*PdVec14Orig)() = 0; }

// Resolve the owning process from the live CR3 (our side-table only — no
// kernel object walk in fault context). Returns -1 for the boot/kernel PD.
static TInt PdOwnerPid(TUint aCr3)
    {
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        if (sProcs[i].iProc && sProcs[i].iPdPhys == aCr3)
            return (TInt)sProcs[i].iProc->iId;
    return -1;
    }

static TBool PdAddrInUserRange(TUint aCr3, TUint aAddr)
    {
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        if (sProcs[i].iProc && sProcs[i].iPdPhys == aCr3)
            {
            if (aAddr >= sProcs[i].iCodeRun &&
                aAddr < sProcs[i].iCodeRun + sProcs[i].iCodeLen) return ETrue;
            if (aAddr >= sProcs[i].iDataRun &&
                aAddr < sProcs[i].iDataRun + sProcs[i].iDataLen) return ETrue;
            if (aAddr >= sProcs[i].iStackRun &&
                aAddr < sProcs[i].iStackRun + sProcs[i].iStackLen) return ETrue;
            return EFalse;
            }
    return EFalse;
    }

// Render a code-segment name for KPrintf. This port's KPrintf
// (variant/genuine_glue.cpp:152) parses only "%[0][width][type]" -- no
// precision, no "*" -- so "%.*s" printed the literal ".*s" and left the
// length argument unconsumed, shifting every later value in the dump (the #UD
// report showed "<.*s> run=d").  Copying into a bounded buffer keeps the name
// and the arguments in step.
static void PdImageName(const TDesC8& aName, char* aDst, TInt aSize)
    {
    TInt n = aName.Length();
    if (n > aSize - 1)
        n = aSize - 1;
    for (TInt i = 0; i < n; ++i)
        aDst[i] = (char)aName.Ptr()[i];
    aDst[n] = 0;
    }

// [PFDIAG-CLEANUP] bounded counter for the non-matching candidate rows.
static TInt sCleanupCandDiag = 0;

// [E1-PAGE0] Boot snapshot of page 0's first four dwords plus a one-shot
// "checked" flag: PdPageFaultC compares them at the FIRST fault of the boot
// and names any writer that touched page 0 in between. Page 0's contents are
// otherwise unattributable (docs/ZERO_PAGE_HAZARD_ANALYSIS.md §2.3: contents
// differ between incidents, no in-tree writer exists). Reads go through a
// runtime base because gcc -O2 folds a constant-null deref into ud2 (see the
// comment in variant/e32load.cpp above the USER-HEAP probe).
static TUint32 sPage0Boot[4] = { 0, 0, 0, 0 };
static TBool sPage0Checked = EFalse;

// [E1-PAGE0] Read page-0 dword i without a constant-null expression.
static inline TUint32 Page0Dword(TInt aI)
    {
    volatile TUint32* p0 = (volatile TUint32*)0u;
    __asm__ __volatile__("" : "+r"(p0));
    return p0[aI];
    }

// [PFDIAG-CLEANUP] present-guarded direct read: the shared identity page
// tables are live under the handler's CR3 (the same CR3 the faulting ring-3
// code used), so a present low-RAM page is directly readable and shows the
// same bytes the CPU saw.  A not-present page (or one in the high 4M
// identity fallback, which backs MMIO) must never be touched -- a wild read
// would re-fault the kernel inside the handler.  KUSafeRead reads via the
// user segment and returned mirage data in this context, so these probes
// are direct.
static TBool PdVaReadable(TUint32 aVa)
    {
    if ((aVa >> 22) >= 32u)     // high 4M identity fallback: MMIO, stay out
        return EFalse;
    return (qemu_page_tables[aVa >> 12] & 1u) != 0;
    }

extern "C" void PdPageFaultC(TUint aCr2, TUint aErr, TUint aEip,
    TUint aUserEsp, TUint aFaultEax, TUint aFaultEdx)
    {
    const TBool user = (aErr & 4u) != 0;
    const TUint cr3 = PdCurrent();
    const TInt pid = PdOwnerPid(cr3);
    const TBool inUser = PdAddrInUserRange(cr3, aCr2);
    // [E1-PAGE0] Loud NULL/near-NULL banner, printed FIRST so the cause
    // cannot be misread as heap or firmware data: any fault whose cr2 or
    // eip lies below one page is a null-object dereference or a wild call
    // through a vptr read from a null object (the three incident shapes in
    // docs/ZERO_PAGE_HAZARD_ANALYSIS.md §2.4). Diagnostic only.
    if (aCr2 < 0x1000u || aEip < 0x1000u)
        KPrintf("PD: *** NULL/near-NULL DEREFERENCE at cr2=0x%08x eip=0x%08x "
                "err=0x%02x pid=%d user=%d (null object or wild vptr call) "
                "***\r\n", aCr2, aEip, aErr, pid, (TInt)user);
    // [E1-PAGE0] One-shot writer-catch at the first fault of the boot:
    // compare page 0's first dwords against the PdInit snapshot. Any
    // difference names a writer that ran between boot and this fault.
    if (!sPage0Checked)
        {
        sPage0Checked = ETrue;
        if (PdVaReadable(0))
            {
            KPrintf("[PAGE0] first-fault check: boot=[%08x %08x %08x %08x] "
                    "now=[%08x %08x %08x %08x] mutated=%d\r\n",
                    sPage0Boot[0], sPage0Boot[1], sPage0Boot[2], sPage0Boot[3],
                    Page0Dword(0), Page0Dword(1), Page0Dword(2), Page0Dword(3),
                    (TInt)(Page0Dword(0) != sPage0Boot[0] ||
                           Page0Dword(1) != sPage0Boot[1] ||
                           Page0Dword(2) != sPage0Boot[2] ||
                           Page0Dword(3) != sPage0Boot[3]));
            }
        else
            KPrintf("[PAGE0] first-fault check: page 0 not present\r\n");
        }
    // [PFDIAG-SNAP0] FIRST words out of the handler, before any banner or
    // long dump: serial printing takes milliseconds, interrupts may be
    // enabled, and another same-process thread can touch the shared heap
    // mid-report.  For the cleanup-pop fault shape the pop core's
    // this-object is the live stack word at [esp+0x24] and the faulting
    // item sits at its [obj+0xc] top (the pop decrements before invoking).
    // Snap0 prints the exact frozen values; the later SNAPSHOT line after
    // the long dumps shows whether the array moved in between.  Present-
    // guarded direct reads (see PdVaReadable).  Inert: print-only.
    if (user && aEip == aCr2 && aUserEsp > 0x1000u && aUserEsp < 0x80000000u)
        {
        const TUint32* spz = (const TUint32*)aUserEsp;
        const TUint32 cz = spz[9];           // [esp+0x24]: wrapper arg1
        if (PdVaReadable(cz + 0xc) && PdVaReadable(cz + 4) &&
            PdVaReadable(cz + 8))
            {
            const TUint32 topz = *(volatile TUint32*)(cz + 0xc);
            TUint32 opz = 0, ipz = 0;
            if (PdVaReadable(topz) && PdVaReadable(topz + 4))
                {
                opz = *(volatile TUint32*)topz;
                ipz = *(volatile TUint32*)(topz + 4);
                }
            KPrintf("[PFDIAG] SNAP0 obj=%08x bot=%08x lim=%08x top=%08x "
                    "[top]=%08x [top+4]=%08x arg1=%08x eip=%08x "
                    "eax=%08x edx=%08x\r\n",
                    cz, *(volatile TUint32*)(cz + 4),
                    *(volatile TUint32*)(cz + 8), topz, opz, ipz, spz[1],
                    aEip, aFaultEax, aFaultEdx);
            }
        }
    KPrintf("PD: #PF pid=%d cr2=0x%08x err=0x%02x eip=0x%08x user=%d inUserRange=%d cr3=0x%x\r\n",
            pid, aCr2, aErr, aEip, (TInt)user, (TInt)inUser, cr3);
    // [PFREG] Diagnostics only: the saved faulting-user EAX/EDX plus a bounded
    // dump of 8 dwords at EDX (vtable pointer) and at EAX (object). Reads are
    // bounded so a bad pointer cannot fault the kernel; the fault's disposition
    // below is unchanged.
    if (user && aCr2 >= 0xf0000000u && aCr2 < 0xf0100000u)
        {
        KPrintf("[PFREG] eax=%08x edx=%08x cr2=%08x eip=%08x\r\n",
                aFaultEax, aFaultEdx, aCr2, aEip);
        for (TInt i = 0; i < 8; ++i)
            {
            TUint32 w = 0;
            if (Kern::KUSafeRead((const TAny*)(aFaultEdx + 4 * i), &w, 4) == 0)
                KPrintf("[PFREG] [edx+%02x]=%08x\r\n", i * 4, w);
            else
                KPrintf("[PFREG] [edx+%02x]=<unreadable>\r\n", i * 4);
            }
        for (TInt i = 0; i < 8; ++i)
            {
            TUint32 w = 0;
            if (Kern::KUSafeRead((const TAny*)(aFaultEax + 4 * i), &w, 4) == 0)
                KPrintf("[PFREG] [eax+%02x]=%08x\r\n", i * 4, w);
            else
                KPrintf("[PFREG] [eax+%02x]=<unreadable>\r\n", i * 4);
            }
        }
    if (aEip > 0x1000u && aEip < 0x80000000u)
        {
            const TUint8* ip = (const TUint8*)aEip;
            KPrintf("PD: #PF bytes@eip:");
            for (TInt i = 0; i < 16; ++i)
                KPrintf(" %02x", ip[i]);
            KPrintf("\r\n");
        }
    DThread* t = TheCurrentThread;
    if (t)
        {
        TBuf8<48> nm;
        t->Name(nm);
        KPrintf("PD: #PF thread=<%s>\r\n", (const char*)nm.Ptr());
        }
    // TEMP DIAG: every chunk + the kernel heap, so the owner of CR2 is named.
    if (user)
        {
        DObjectCon* chunks = K::Containers[EChunk];
        chunks->Wait();
        KPrintf("PD: #PF chunks n=%d heap base=%x max=%x\r\n",
                chunks->Count(), (TUint)K::HeapInfo.iBase,
                (TUint)K::HeapInfo.iMaxSize);
        for (TInt i = 0; i < chunks->Count(); ++i)
            {
            DChunk* c = (DChunk*)(*chunks)[i];
            TBuf8<32> cnm;
            c->Name(cnm);
            KPrintf("PD: #PF chunk[%d] <%s> base=%x size=%x max=%x att=%x\r\n",
                    i, (const char*)cnm.Ptr(), (TUint)c->Base(),
                    (TUint)c->Size(), (TUint)c->MaxSize(),
                    (TUint)c->iAttributes);
            }
        chunks->Signal();
        }
    // Page-table walk under the faulting CR3: who owns VA(cr2)/VA(eip)?
    TUint walkCr;
    asm volatile("mov %0, %%cr3" : "=r"(walkCr));
    const TUint32* curPd = (const TUint32*)walkCr;
    for (TUint va = aCr2; ; va = aEip)
        {
        TUint32 pde = curPd[va >> 22];
        // PDE bit 7 (PS) marks a 4M page: there is no PT level under it, so
        // the PDE itself carries present/U/S and `pde & 0xfffff000` is a frame
        // base, not a page-table address.  Following it as a PT used to print
        // a meaningless PTE and claim present=0 for a live 4M mapping.
        const TBool pdePs = (pde & 0x80u) != 0;
        TUint32 pte = 0;
        TBool present = EFalse;
        TBool us = EFalse;
        if (pde & 1)
            {
            if (pdePs)
                {
                present = ETrue;
                us = (pde & 4u) != 0;
                }
            else
                {
                const TUint32* pt = (const TUint32*)(pde & 0xfffff000u);
                pte = pt[(va >> 12) & 0x3ff];
                present = (pte & 1u) != 0;
                us = (pte & 4u) != 0;
                }
            }
        KPrintf("PD: #PF walk va=%08x pde=%08x pte=%08x ps=%d present=%d us=%d\r\n",
                va, pde, pte, (TInt)pdePs, (TInt)present, (TInt)us);
        if (va == aEip)
            break;
        }
    // User stack at the fault: shows the call chain that led here.
    if (aUserEsp > 0x1000u && aUserEsp < 0x80000000u)
        {
        const TUint32* sp = (const TUint32*)aUserEsp;
        KPrintf("PD: #PF ustack:");
        for (TInt i = 0; i < 16; ++i)
            KPrintf(" %x", sp[i]);
        KPrintf("\r\n");
        }
    // [PFDIAG] The faulting user stack, resolved.  Raw hex says nothing on
    // its own -- a wild ESP and a truncated chain look identical -- so each
    // value is run through the kernel's own address walk (Kern::CodeSeg-
    // FromAddress under DCodeSeg::Wait(), the lookup PortPanicStackScan in
    // variant/e32load.cpp:2963 applies to the kernel stack at panic time).
    // Diagnostics only: the fault's disposition further down is untouched.
    // [PFDIAG64] The window is 64 dwords, not 16: a pop-and-destroy fault
    // inside CCleanup puts its live caller just past the old 16-dword window
    // (the wrapper/export/export-caller chain eats 12+ words before the
    // return address that names the requesting image).
    if (user)
        {
        KPrintf("[PFDIAG] esp=%08x eip=%08x cr2=%08x err=%02x pid=%d\r\n",
                aUserEsp, aEip, aCr2, aErr, pid);
        // [PFDIAG-SNAP] First words out of the handler, before any long
        // dumps (serial printing may let another same-process thread run
        // and touch the shared heap): the pop core's this-object is the
        // live stack word at [esp+0x24]; snapshot its bottom/limit/top and
        // the faulting item's two dwords exactly as the frozen CPU sees
        // them.  Present-guarded direct reads (see PdVaReadable).
        if (aUserEsp > 0x1000u && aUserEsp < 0x80000000u)
            {
            const TUint32* spx = (const TUint32*)aUserEsp;
            const TUint32 c = spx[9];           // [esp+0x24]: wrapper arg1
            const TUint32 arg1 = spx[1];       // [esp+0x04]: pushed iPtr
            if (PdVaReadable(c + 0xc) && PdVaReadable(c + 4) &&
                PdVaReadable(c + 8))
                {
                const TUint32 bot = *(volatile TUint32*)(c + 4);
                const TUint32 lim = *(volatile TUint32*)(c + 8);
                const TUint32 top = *(volatile TUint32*)(c + 0xc);
                TUint32 op = 0, ip = 0;
                if (PdVaReadable(top) && PdVaReadable(top + 4))
                    {
                    op = *(volatile TUint32*)top;
                    ip = *(volatile TUint32*)(top + 4);
                    }
                KPrintf("[PFDIAG] SNAPSHOT obj=%08x bot=%08x lim=%08x "
                        "top=%08x [top]=%08x [top+4]=%08x arg1=%08x\r\n",
                        c, bot, lim, top, op, ip, arg1);
                }
            }
        if (aUserEsp > 0x1000u && aUserEsp < 0x80000000u)
            {
            // Owner row from our side table, as the #UD hook does.  CodeSeg-
            // FromAddress dereferences it, so an unresolvable pid (a fault
            // under a CR3 we do not own) skips resolution instead.
            DProcess* owner = 0;
            for (TInt i = 0; i < KMaxPdProcs; ++i)
                if (sProcs[i].iProc && (TInt)sProcs[i].iProc->iId == pid)
                    owner = sProcs[i].iProc;
            const TUint32* sp = (const TUint32*)aUserEsp;
            if (owner)
                DCodeSeg::Wait();
            for (TInt i = 0; i < 64; ++i)
                {
                const TUint32 v = sp[i];
                DCodeSeg* s = owner ? Kern::CodeSegFromAddress(v, owner) : 0;
                if (s && s->iRootName.Length())
                    {
                    char nm[40];
                    PdImageName(s->iRootName, nm, sizeof(nm));
                    KPrintf("[PFDIAG] [esp+%02x]=%08x <%s>+0x%x\r\n",
                            i * 4, v, nm, v - (TUint)s->iRunAddress);
                    }
                else
                    KPrintf("[PFDIAG] [esp+%02x]=%08x -\r\n", i * 4, v);
                }
            // [PFDIAG-CLEANUP] (inert, print-only): a #PF whose EIP is a
            // garbage callee value (err=0x05, eip==cr2) fired inside the
            // CCleanup pop core is a cleanup item invoked through a bad
            // operation pointer.  The item array names the pusher: items
            // are {iOperation@+0, iPtr@+4}, bottom=[obj+4], top=[obj+0xc].
            // The CCleanup object pointer is itself a stack word (the pop
            // core received it as its this-argument).  KUSafeRead reads via
            // the user segment and returned mirage data in this handler
            // context, so every probe here is a present-guarded DIRECT read
            // under the handler's own CR3 (the shared identity PTs are
            // live); a not-present page is never touched.
            for (TInt w = 0; w < 64; ++w)
                {
                const TUint32 c = sp[w];
                if (c < 0x100000u || c >= 0x80000000u ||
                    !PdVaReadable(c + 0xc))
                    continue;
                const TUint32 bot = PdVaReadable(c + 4) ?
                    *(volatile TUint32*)(c + 4) : 0;
                const TUint32 top = *(volatile TUint32*)(c + 0xc);
                if (bot < 0x1000u || top < bot || top >= 0x80000000u ||
                    ((top - bot) & 7u) || (top - bot) > 0x8000u)
                    continue;
                // The pop core decrements top BEFORE it invokes the item,
                // so the faulting item sits AT [top] (== bottom when the
                // array emptied); match it against the fault EIP and the
                // pushed iPtr ([esp+4]), or at [top-8] for a shape that
                // has not decremented.
                const TUint32 arg1 = sp[1];
                TUint32 itemAddr = 0;
                if (PdVaReadable(top) && PdVaReadable(top + 4) &&
                    *(volatile TUint32*)top == aEip &&
                    *(volatile TUint32*)(top + 4) == arg1)
                    itemAddr = top;
                else if (top >= bot + 8u && PdVaReadable(top - 8) &&
                         PdVaReadable(top - 4) &&
                         *(volatile TUint32*)(top - 8) == aEip &&
                         *(volatile TUint32*)(top - 4) == arg1)
                    itemAddr = top - 8;
                if (!itemAddr)
                    {
                    // Bounded candidate rows (first 6): if the faulting
                    // item never matches, the object's raw direct-read
                    // fields still name the layout that defeated the checks.
                    if (++sCleanupCandDiag <= 6)
                        KPrintf("[PFDIAG] cleanup-cand@%08x "
                                "[%08x %08x %08x %08x] eip=%08x arg1=%08x\r\n",
                                c, *(volatile TUint32*)c, bot,
                                PdVaReadable(c + 8) ?
                                *(volatile TUint32*)(c + 8) : 0,
                                top, aEip, arg1);
                    continue;
                    }
                KPrintf("[PFDIAG] CCleanup obj=%08x [0]=%08x bottom=%08x "
                        "[8]=%08x top=%08x items=%d fault-item@%08x\r\n",
                        c, *(volatile TUint32*)c, bot,
                        PdVaReadable(c + 8) ?
                        *(volatile TUint32*)(c + 8) : 0,
                        top, (TInt)((top - bot) >> 3), itemAddr);
                for (TUint32 a = bot; a < top + 8u && (a - bot) < 0x1000u;
                     a += 8)
                    {
                    if (!PdVaReadable(a) || !PdVaReadable(a + 4))
                        {
                        KPrintf("[PFDIAG] item@%08x <unreadable>\r\n", a);
                        break;
                        }
                    const TUint32 op = *(volatile TUint32*)a;
                    const TUint32 ip = *(volatile TUint32*)(a + 4);
                    DCodeSeg* so = owner ? Kern::CodeSegFromAddress(op, owner) : 0;
                    DCodeSeg* si = owner ? Kern::CodeSegFromAddress(ip, owner) : 0;
                    char no[24]; char ni[24];
                    no[0] = 0; ni[0] = 0;
                    if (so && so->iRootName.Length())
                        PdImageName(so->iRootName, no, sizeof(no));
                    if (si && si->iRootName.Length())
                        PdImageName(si->iRootName, ni, sizeof(ni));
                    if (no[0] && ni[0])
                        KPrintf("[PFDIAG] item@%08x op=%08x <%s>+0x%x "
                                "ptr=%08x <%s>+0x%x\r\n",
                                a, op, no, op - (TUint)so->iRunAddress,
                                ip, ni, ip - (TUint)si->iRunAddress);
                    else if (no[0])
                        KPrintf("[PFDIAG] item@%08x op=%08x <%s>+0x%x ptr=%08x\r\n",
                                a, op, no, op - (TUint)so->iRunAddress, ip);
                    else if (ni[0])
                        KPrintf("[PFDIAG] item@%08x op=%08x ptr=%08x <%s>+0x%x\r\n",
                                a, op, ip, ni, ip - (TUint)si->iRunAddress);
                    else
                        KPrintf("[PFDIAG] item@%08x op=%08x ptr=%08x\r\n",
                                a, op, ip);
                    }
                // The faulting item's neighbourhood: what object or cell
                // its 8 bytes sit inside/next to.
                if (PdVaReadable(itemAddr - 0x10))
                    {
                    KPrintf("[PFDIAG] item-nbhd@%08x:", itemAddr - 0x10);
                    for (TInt q = 0; q < 12; ++q)
                        {
                        const TUint32 va = itemAddr - 0x10 + 4 * q;
                        KPrintf(" %08x", PdVaReadable(va) ?
                                 *(volatile TUint32*)va : 0xdeadbeefu);
                        }
                    KPrintf("\r\n");
                    }
                // The low IVT page the earlier waves' raw-top shape lands
                // in: bounded one-shot dump of the real-mode IVT slots the
                // trap-stub fingerprint was matched against.
                if (PdVaReadable(0x2c0))
                    {
                    KPrintf("[PFDIAG] ivt@0x2c0:");
                    for (TInt q = 0; q < 16; ++q)
                        KPrintf(" %08x", *(volatile TUint32*)(0x2c0 + 4 * q));
                    KPrintf("\r\n");
                    }
                break;   // faulting item matched: this is the array
                }
            if (owner)
                DCodeSeg::Signal();
            }
        else
            KPrintf("[PFDIAG] esp outside user range; no stack scan\r\n");
        }
    if (user)
        {
        // Full EKA2 exception delivery to the owning DThread (via the genuine
        // TPagingExcTrap in ckernel.cia) is out of scope: that machinery is not
        // linked into this image and cannot be reached from the raw IDT stub
        // without kernelhwsrv edits. Documented in docs/r1_mmu_4k_upgrade.md.
        K::PanicKernExec(KErrGeneral);  // does not return
        }
    else
        Kern::Fault("PD-KernelPF", K::ESystemException);  // kernel bug
    }

// #UD report (the PdInvalidOpcodeStub above calls this, then chains to the
// genuine vector). Names the faulting frame, the bytes at EIP, the 16 dwords
// of the user stack, and the owned code range EIP falls in -- an offset like
// EIP=0x0f reported against its code run address is a raw code-section offset,
// not a bad instruction in a real image. Diagnostic only: nothing here alters
// the fault.
extern "C" void PdInvalidOpcodeC(TUint aEip, TUint aCs, TUint aUserEsp,
                                 TUint aKEsp)
    {
    const TBool user = (aCs & 3u) == 3u;
    const TUint cr3 = PdCurrent();
    const TInt pid = PdOwnerPid(cr3);
    KPrintf("PD: #UD pid=%d eip=0x%08x cs=0x%x ss3=%d uesp=0x%08x cr3=0x%x\r\n",
            pid, aEip, aCs, (TInt)user, aUserEsp, cr3);
    if (aEip > 0x1000u && aEip < 0x80000000u)
        {
        const TUint8* ip = (const TUint8*)aEip;
        KPrintf("PD: #UD bytes@eip:");
        for (TInt i = 0; i < 16; ++i)
            KPrintf(" %02x", ip[i]);
        KPrintf("\r\n");
        }
    if (!user && aKEsp > 0x1000u && aKEsp < 0x80000000u)
        {
        // Ring-0 fault: the interrupted ESP is aKEsp (the stub computes it
        // from the CPU frame; the printed uesp above is stale slot data for
        // this case).  The dwords from aKEsp upward are the interrupted
        // stack's most recent values -- return addresses name the caller
        // chain against kernfull.elf's symbol table.
        KPrintf("PD: #UD kstack@0x%08x:", aKEsp);
        const TUint32* kp = (const TUint32*)aKEsp;
        for (TInt i = 0; i < 24; ++i)
            KPrintf(" %08x", kp[i]);
        KPrintf("\r\n");
        }
    if (user && aUserEsp > 0x1000u && aUserEsp < 0x80000000u)
        {
        const TUint32* sp = (const TUint32*)aUserEsp;
        KPrintf("PD: #UD ustack:");
        for (TInt i = 0; i < 16; ++i)
            KPrintf(" %x", sp[i]);
        KPrintf("\r\n");
        }
    DThread* cur = TheCurrentThread;
    if (cur)
        {
        TBuf8<48> nm;
        cur->Name(nm);
        KPrintf("PD: #UD thread=<%s>\r\n", (const char*)nm.Ptr());
        }
    // Owner and owned code range from our side table: no lock, always safe.
    DProcess* owner = 0;
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        if (sProcs[i].iProc && (TInt)sProcs[i].iProc->iId == pid)
            owner = sProcs[i].iProc;
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        {
        if (sProcs[i].iProc != owner || !owner)
            continue;
        if (aEip >= sProcs[i].iCodeRun &&
            aEip < sProcs[i].iCodeRun + sProcs[i].iCodeLen)
            KPrintf("PD: #UD eip in owned code: run=%x off=%x len=%x\r\n",
                    sProcs[i].iCodeRun, aEip - sProcs[i].iCodeRun,
                    sProcs[i].iCodeLen);
        }
    // Named image, best effort.  DCodeSeg::Wait() blocks, so it is only taken
    // when the faulting thread holds no critical section and the kernel is
    // unlocked; otherwise the stub still chains and the report above stands.
    // (Same test as the genuine __CHECK_LOCK_STATE__ assertions.)
    const TBool canLock = cur && !cur->iNThread.iCsCount &&
                          !TheScheduler.iKernCSLocked;
    if (user && !canLock)
        KPrintf("PD: #UD code-seg name skipped (cs=%d kernLocked=%d)\r\n",
                cur ? cur->iNThread.iCsCount : -1, TheScheduler.iKernCSLocked);
    else if (user)
        {
        DCodeSeg::Wait();
        DCodeSeg* s = Kern::CodeSegFromAddress(aEip, owner);
        if (s && s->iRootName.Length())
            {
            char nm[40];
            PdImageName(s->iRootName, nm, sizeof(nm));
            KPrintf("PD: #UD eip in codeseg <%s> run=%x entry=%x size=%x\r\n",
                    nm, (TUint)s->iRunAddress, (TUint)s->iEntryPtVeneer,
                    (TUint)s->iSize);
            }
        else
            KPrintf("PD: #UD eip in no known codeseg (pid=%d owner=%x)\r\n",
                    pid, (TUint)owner);
        // [UDDIAG] Resolve the faulting user stack exactly as [PFDIAG] does
        // for a #PF above (pd.cpp:470-513).  EIP=0xb0000 with 0xff bytes is a
        // wild jump: the return addresses, not the opcode, name the caller.
        // Diagnostic only -- the chained genuine vector still handles the
        // exception.  Under DCodeSeg::Wait() here, so CodeSegFromAddress is
        // safe to call for each slot.
        // [UDDIAG] One summary row before the slots: pid, owner, and a
        // codeseg census so a wall of '-' is attributable on its face
        // (owner unknown, nothing attached to this pid, or an empty list).
        // Same GlobalList walk the kern_shell "segs" command takes, and we
        // are under DCodeSeg::Wait() here so it is safe.
        {
        TInt owned = 0, total = 0;
        for (SDblQueLink* pL = DCodeSeg::GlobalList.First();
             pL != &DCodeSeg::GlobalList.iA; pL = pL->iNext)
            {
            ++total;
            if (owner && _LOFF(pL, DCodeSeg, iLink)->iAttachProcess == owner)
                ++owned;
            }
        const char* why = !owner ? " owner pid not in side table"
                        : !total ? " global codeseg list empty"
                        : !owned ? " no codeseg attached to this pid"
                        : "";
        KPrintf("[UDDIAG] pid=%d owner=%08x codesegs=%d of %d%s\r\n",
                pid, (TUint)owner, owned, total, why);
        }
        if (aUserEsp > 0x1000u && aUserEsp < 0x80000000u)
            {
            const TUint32* sp = (const TUint32*)aUserEsp;
            for (TInt i = 0; i < 16; ++i)
                {
                const TUint32 v = sp[i];
                DCodeSeg* ds = Kern::CodeSegFromAddress(v, owner);
                if (ds && ds->iRootName.Length())
                    {
                    char dnm[40];
                    PdImageName(ds->iRootName, dnm, sizeof(dnm));
                    KPrintf("[UDDIAG] [esp+%02x]=%08x <%s>+0x%x\r\n",
                            i * 4, v, dnm, v - (TUint)ds->iRunAddress);
                    // [UDCSITE] The 12 bytes before the return address hold
                    // the call that pushed it.  KUSafeRead bounds the read to
                    // the user-mapped pages (same pattern as [PFREG] above).
                    if (v >= 0x1000u)
                        {
                        TUint8 b[12];
                        if (Kern::KUSafeRead((const TAny*)(v - 12), b, 12) == 0)
                            {
                            const TUint32 w0 = b[0] | (b[1] << 8) |
                                (b[2] << 16) | ((TUint32)b[3] << 24);
                            const TUint32 w1 = b[4] | (b[5] << 8) |
                                (b[6] << 16) | ((TUint32)b[7] << 24);
                            const TUint32 w2 = b[8] | (b[9] << 8) |
                                (b[10] << 16) | ((TUint32)b[11] << 24);
                            KPrintf("[UDCSITE] ret=%08x pre=%08x %08x %08x",
                                    v, w0, w1, w2);
                            // Decode a call ending exactly at the return
                            // address: ff 15 = call [mem], ff /2 = call
                            // r/m32, e8 = call rel32.
                            if (b[6] == 0xff && b[7] == 0x15)
                                KPrintf(" call [0x%08x]",
                                        b[8] | (b[9] << 8) | (b[10] << 16) |
                                        ((TUint32)b[11] << 24));
                            else if (b[7] == 0xe8)
                                KPrintf(" call 0x%08x rel32", v +
                                        (TInt32)(b[8] | (b[9] << 8) |
                                        (b[10] << 16) | ((TUint32)b[11] << 24)));
                            else if (b[10] == 0xff && ((b[11] >> 3) & 7) == 2)
                                KPrintf(" call r/m32 (ff %02x)", b[11]);
                            else if (b[9] == 0xff && ((b[10] >> 3) & 7) == 2)
                                KPrintf(" call r/m32 (ff %02x %02x)",
                                        b[10], b[11]);
                            else if (b[6] == 0xff && ((b[7] >> 3) & 7) == 2)
                                KPrintf(" call r/m32 (ff %02x %02x %02x %02x)",
                                        b[7], b[8], b[9], b[10]);
                            KPrintf("\r\n");
                            }
                        else
                            KPrintf("[UDCSITE] ret=%08x pre=<unreadable>\r\n",
                                    v);
                        }
                    }
                else
                    KPrintf("[UDDIAG] [esp+%02x]=%08x -\r\n", i * 4, v);
                }
            }
        DCodeSeg::Signal();
        }
    }

void PdInit()
    {
    if (sPdInitialised)
        return;
    sPdInitialised = ETrue;
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        {
        sProcs[i].iProc = 0;
        sProcs[i].iPdPhys = 0;
        }
    // Demote known kernel-only pages to supervisor (4K granularity) before
    // any user process is created.
    LockKernelPages();
    // [E1-PAGE0] Freeze page 0's first four dwords at boot: the #PF
    // handler's one-shot check compares against these to name any writer.
    if (qemu_page_tables[0] & 1u)
        for (TInt i = 0; i < 4; ++i)
            sPage0Boot[i] = Page0Dword(i);
    // [MAGIC-CHAIN] Save the genuine #PF vector first: the stub chains to
    // it whenever the faulting thread has a magic exception handler armed
    // (the kernel's exception-immune SafeRead/USafeWrite helpers).  Without
    // a saved vector the stub cannot chain, so vector 14 is only replaced
    // when the genuine entry was actually present.
    PdVec14Orig = TheExcVectors[14];
    if (PdVec14Orig)
        TheExcVectors[14] = (void (*)())&PdPageFaultStub;
    // #UD diagnostic, chained: the genuine vector is kept so the stub can
    // re-enter it after reporting. Without a saved vector there is nothing to
    // chain to, so leave vector 6 alone rather than jump through NULL.
    PdVec6Orig = TheExcVectors[6];
    if (PdVec6Orig)
        TheExcVectors[6] = (void (*)())&PdInvalidOpcodeStub;
    TheScheduler.SetProcessHandler((TLinAddr)&PdProcessSwitch);
    KPrintf("PD: PdInit 4K paging: PD pool=%d procs, PT pool=%d pages, Vec6=%x (orig=%x), Vec14=%x, processHandler=%x\r\n",
            KMaxPdProcs, KNumPt, (TUint)TheExcVectors[6], (TUint)PdVec6Orig,
            (TUint)TheExcVectors[14], (TUint)&PdProcessSwitch);
    PdDump4K("boot");
    }

// Direct-UART proof (KPrintf output is not yet wired at HwInit0 time).
// Prints CR3, CR0, PDE[0] (must be a PT phys | 7 with PS=0 — not a 4M 0x87
// PDE), the high 4M fallback PDE, and sample kernel/user PTE U/S bits.
void PdDump4K(const char* aTag)
    {
    TUint cr0, cr3, cr4;
    __asm__ __volatile__("call Mmu_Status" : "=a"(cr0), "=d"(cr3), "=c"(cr4) :: "memory");
    TUint32 pde0 = qemu_page_dir[0];
    TUint32 pdeHi = qemu_page_dir[1006];  // local APIC 4M region
    TUint32 pteKernel = qemu_page_tables[0x100];      // 0x100000 kernel text
    TUint32 pteUser = qemu_page_tables[8 * 1024];     // 0x2000000 user run
    TUint32 pte0 = qemu_page_tables[0];               // [E1-PAGE0] page-0 state
    QemuUart::Puts("PD: "); QemuUart::Puts(aTag);
    QemuUart::Puts(" CR3="); QemuUart::PutHex(cr3);
    QemuUart::Puts(" CR0="); QemuUart::PutHex(cr0);
    QemuUart::Puts(" PDE0="); QemuUart::PutHex(pde0);
    QemuUart::Puts(" PDEhi="); QemuUart::PutHex(pdeHi);
    QemuUart::Puts(" KPTE="); QemuUart::PutHex(pteKernel);
    QemuUart::Puts(" UPTE="); QemuUart::PutHex(pteUser);
    // [E1-PAGE0] One-time verdict on page 0 itself: present? user-accessible?
    // What did the boot snapshot see at [0..0xF]? (PT read only; no VA-0
    // dereference here.)
    QemuUart::Puts(" PTE0="); QemuUart::PutHex(pte0);
    QemuUart::Puts(" page0=");
    if (!(pte0 & 1u))
        QemuUart::Puts("NOT-PRESENT");
    else if (pte0 & 0x04u)
        QemuUart::Puts("USER-RW");
    else
        QemuUart::Puts("SUPERVISOR-ONLY");
    QemuUart::Puts(" [0]="); QemuUart::PutHex(sPage0Boot[0]);
    QemuUart::Puts(" supPtes="); QemuUart::PutHex(CountSupervisorPtes());
    QemuUart::Puts("\r\n");
    }

void PdSwitch(TUint aPdPhys)
    {
    if (aPdPhys)
        asm volatile("mov cr3, %0" : : "r"(aPdPhys) : "memory");
    }

TUint PdCurrent()
    {
    TUint cr3;
    asm volatile("mov %0, cr3" : "=r"(cr3));
    return cr3;
    }

void PdMapUserRange(TUint aVaddr, TUint aSize)
    { SetUsRange(aVaddr, aSize, ETrue); }

void PdMapKernelRange(TUint aVaddr, TUint aSize)
    { SetUsRange(aVaddr, aSize, EFalse); }

void PdMapUser(DProcess* aProc, TUint aVaddr, TUint aPhys, TUint aSize)
    {
    SetUsRange(aVaddr, aSize, ETrue);
    for (TInt i = 0; i < KMaxPdProcs; ++i)
        if (sProcs[i].iProc == aProc && sProcs[i].iPdPhys)
            {
            KPrintf("PD: PdMapUser proc=%x v=%x p=%x len=%u -> U/S=1 (4K)\r\n",
                    (TUint)aProc, aVaddr, aPhys, aSize);
            return;
            }
    }

void PdMapData(DProcess* aProc, TUint aVaddr, TUint aPhys, TUint aSize)
    {
    // User data pages get the same U/S=1 treatment as code.
    PdMapUser(aProc, aVaddr, aPhys, aSize);
    }

void PdMapKernel(DProcess* aProc, TUint aVaddr, TUint aSize)
    {
    SetUsRange(aVaddr, aSize, EFalse);
    KPrintf("PD: PdMapKernel proc=%x v=%x len=%u -> U/S=0 (4K)\r\n",
            (TUint)aProc, aVaddr, aSize);
    }
