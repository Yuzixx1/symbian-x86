// qemu_variant_asic.cpp — QEMU Asic variant for the full Kern image.
//
// Genuine contract: kernel/eka/include/kernel/x86/assp.h class Asic (11 pure
// virtuals) + TVariantInitialise2. This subclass drives i8259/PIC, i8254/PIT,
// COM1, CMOS RTC and VGA-text. Hardware init order mirrors genuine baseports:
// Init1 (early, IRQ masked) -> ... -> Init3 (unmask + spawn shell thread).

#include <x86.h>
#include <e32hal.h>
#include <nk_trace.h>           // KPrintf
#include <kernel/kernel.h>
#include <kernel/kern_priv.h>   // SThreadCreateInfo / Kern::ThreadCreate (boot DThread)
#include "qemu_variant.h"

// QEMU drivers (variant/qemu_assp.cpp, linked in): plain builtins here so the
// genuine e32def.h typedefs never clash textually (cf. genuine_glue.cpp).
namespace QemuUart
    {
    void Init();
    void PutC(char aC);
    void EnableRxIrq();
    }
namespace QemuPit
    {
    void Setup(unsigned aHz);
    }
namespace QemuIrq
    {
    void RemapPic(unsigned char aMasterBase, unsigned char aSlaveBase);
    void Enable(int aIrq);
    void Disable(int aIrq);
    }

// (VgaTeletype, X86IrqDispatcher, ShellSpawnFull shared via qemu_variant.h.)
void GenuineBootLaunch();  // variant/e32load.cpp: genuine startup-chain boot
                           // list (EFILE/EFSRV -> ESTART -> EWSRV -> ESHELL)

extern "C" void* memclr(void* aTrg, unsigned aLength);
_LIT(KLitGenuineBoot, "GenuineBoot");

static TInt GenuineBootDThreadFn(TAny*)
    {
    GenuineBootLaunch();
    return 0;
    }

// The genuine chain must run on a real DThread: E32Run() calls the kernel
// heap + container mutexes, and invoking it directly from Asic::Init3 (the
// nanokernel start thread) faults K::Fault(EMutexWaitNotDThread=98).  Spawn a
// short-lived supervisor DThread exactly like ShellSpawnFull() does, at a
// higher priority so the banners precede the interactive prompt.
static void GenuineBootSpawn()
    {
    SThreadCreateInfo info;
    memclr(&info, sizeof(info));
    info.iType = EThreadSupervisor;
    info.iFunction = GenuineBootDThreadFn;
    info.iPtr = 0;
    info.iSupervisorStack = 0;  // auto-allocate
    info.iSupervisorStackSize = 0x8000;
    info.iInitialThreadPriority = 12;  // shell is 10
    info.iName.Set(KLitGenuineBoot);
    info.iTotalSize = sizeof(info);
    KPrintf("KERN spawning genuine boot DThread...\r\n");
    NKern::ThreadEnterCS();
    TInt r = Kern::ThreadCreate(info);
    DThread* pT = (DThread*)info.iHandle;
    if (r == KErrNone)
        Kern::ThreadResume(*pT);
    NKern::ThreadLeaveCS();
    if (r != KErrNone)
        KPrintf("KERN genuine boot spawn failed r=%d\r\n", r);
    }

static inline void Out8(unsigned short aPort, unsigned char aVal)
    { __asm__ __volatile__("out %1, %0" : : "a"(aVal), "Nd"(aPort)); }
static inline unsigned char In8(unsigned short aPort)
    { unsigned char v; __asm__ __volatile__("in %0, %1" : "=a"(v) : "Nd"(aPort)); return v; }

class QemuVariantAsic : public Asic
    {
public:
    virtual TMachineStartupType StartupReason();
    virtual void Init1();
    virtual void Init3();
    virtual void DebugOutput(TUint aChar);
    virtual void Idle();
    virtual TInt MsTickPeriod();
    virtual TInt SystemTimeInSecondsFrom2000(TInt& aTime);
    virtual TInt SetSystemTimeInSecondsFrom2000(TInt aTime);
    virtual TUint32 NanoWaitCalibration();
    virtual TInt VariantHal(TInt aFunction, TAny* a1, TAny* a2);
    virtual TPtr8 MachineConfiguration();
    };

static QemuVariantAsic gAsic;
static TMachineConfig gMachineConfig;

TMachineStartupType QemuVariantAsic::StartupReason()
    {
    return EStartupColdReset;  // QEMU has no reset-cause register
    }

void QemuVariantAsic::Init1()
    {
    // Mask everything across the PIC remap (an IRQ through a half-built
    // mapping would land on the old bootcpu IDT with the wrong vector).
    Out8(0x21, 0xFF);
    Out8(0xA1, 0xFF);
    QemuIrq::RemapPic(0x30, 0x38);  // HW IRQs at 0x30+: 0x20/0x21 are the
                                    // genuine exec-call gates (vectors.cia)
    Out8(0x21, 0xFF);
    Out8(0xA1, 0xFF);
    QemuPit::Setup(1000);
    QemuIrqBindTickKbd();  // bind ISRs now; IRQ stays masked until Init3
    X86::SetIrqHandler((TLinAddr)&X86IrqDispatcher);
    // IRQ0/IRQ1 stay masked until Init3: NTimerQ::Init1 runs later in A::Init1
    // and a tick before then would hit an uninitialised timer queue.
    }

// EHalGroupVariant handler.  UserHal::MachineInfo (EUSER us_exec.cpp:6040)
// calls Exec::HalFunction(EHalGroupVariant, EVariantHalVariantInfo, ...) and
// treats the attribute as "must always be implemented!"; without it the call
// returns KErrNotSupported and CFontStore::ConstructL (FNTSTORE.CPP:2250)
// leaves, so genuine FBSERV panics KFBSERVPanicCategory KErrServerTerminated
// (-15) in FbsMain's TRAP assert.  Answer with a zeroed TVariantInfoV01: the
// port has no ROM header, LEDs or clock probe, and every other field
// (display/pointing/keyboard) MachineInfo fills from other HAL groups is
// optional there.
static TInt VariantHalFunction(TAny*, TInt aFunction, TAny* a1, TAny*)
    {
    if (aFunction != EVariantHalVariantInfo)
        return KErrNotSupported;
    TVariantInfoV01 info;
    for (TUint i = 0; i < sizeof(info); ++i)
        ((TUint8*)&info)[i] = 0;
    info.iProcessorClockInKHz = 1000000;  // nominal QEMU TSC-speed placeholder
    info.iSpeedFactor = 100;              // 100% of reference speed
    Kern::InfoCopy(*(TDes8*)a1, TPtrC8((const TUint8*)&info, sizeof(info)));
    return KErrNone;
    }

void QemuVariantHalRegister()
    {
    // Kern::AddHalEntry refuses EHalGroupVariant/Kernel/Power by design
    // (sutils.cpp:83), so the variant group entry is written directly into
    // K::HalEntryArray -- the same array ExecHandler::HalFunction (sexec.cpp:
    // 1502) dispatches through.  K::Init3 zeroed the array before Init3 ran.
    NKern::LockSystem();
    K::HalEntryArray[EHalGroupVariant].iFunction = &VariantHalFunction;
    K::HalEntryArray[EHalGroupVariant].iPtr = 0;
    NKern::UnlockSystem();
    KPrintf("VARIANT: EHalGroupVariant(%d) entry installed\r\n", (TInt)EHalGroupVariant);
    }

void QemuVariantAsic::Init3()
    {
    QemuUart::EnableRxIrq();  // RDA interrupt (ISR drains RBR to input ring)

    QemuIrq::Enable(0);       // PIT tick -> genuine NTimerQ::Tick
    QemuIrq::Enable(1);       // PS/2 keyboard
    QemuIrq::Enable(4);       // COM1 receive
    // Re-arm the keyboard after the final PIC remask, exactly like the mouse
    // driver's shell-time re-arm: rebind IRQ1, flush stale 8042 bytes (so the
    // edge-triggered line is low), then unmask via read-modify-write.
    QemuKbdArm();

    // K::Init3 already allocated K::HalEntryArray before A::Init3 (sinit.cpp),
    // so the display group can be registered from pure variant code.
    QemuDisplayRegisterHal();
    QemuVariantHalRegister();

    // Mount the first partition of the first AHCI disk (dev 4, part 0 as
    // discovered by QEMU: "ahci: port 0 QEMU HARDDISK"). The first FatMount
    // claims the next free drive letter, i.e. C: — the boot volume that
    // GenuineBootTry/E32LoadDll read via FatUse('C') + FatReadPath.
    TInt mr = FatMount(4, 0);  // dev 4, part 0 -> C:
    if (mr != KErrNone)
        KPrintf("KERN FatMount(4,0) failed r=%d\r\n", mr);
    // Plain `qemu -cdrom ... -boot d` has no -drive at all: the end-user
    // programs arrive as a GRUB Multiboot module, snapshotted into high RAM
    // as read-only block device 8. Mount that image as X:. When an AHCI disk
    // IS attached (dev 4 = C:) keep the historical X: alias for the existing
    // -drive based tests. FatMountAlias adds a letter without stealing the
    // active drive; on a diskless boot X: becomes the active volume so DIR /
    // CALC work immediately. VOL / DRIVE / TYPE read the same volume table.
    if (QemuRamdiskPresent())
        {
        const TBool hadActive = FatCurLetter() != 0;
        if (FatMountAlias(8, 0, 'X') == KErrNone)
            {
            if (!hadActive) FatUse('X');
            const char* marker = "X: mounted (programs from GRUB module)\r\n";
            while (*marker) QemuUart::PutC(*marker++);
            }
        }
    else if (FatMountAlias(4, 0, 'X') == KErrNone) {
        const char* marker = "X: mounted (programs)\r\n";
        while (*marker) QemuUart::PutC(*marker++);
    }
    // S-02/G-01: install the port exec traps (exec-81 FsRegisterThread wrap +
    // slim ctl slot 270 ops 2/3/4), then boot the GENUINE startup chain where
    // its components are staged on the boot volume (\EFILE/\EFSRV -> \ESTART
    // -> \EWSRV -> \ESHELL, probed by FAT presence). GenuineBootLaunch() runs
    // on a supervisor DThread (not Init3's nanokernel thread, which cannot
    // take kernel mutexes). FAT is mounted above, so images load here just as
    // the shell's RunImage loads.
    PortTrapExecInstall();
    // [SUPSTACK] User threads default to K::SupervisorThreadStackSize (4 KiB,
    // memmodel/epoc/direct/x86/xinit.cpp:32).  PROVEN by the loadershim13
    // bracket: the EIKSRVS process's DllLock (kernel heap 0x01023848) sits
    // only 0x2e0 bytes BELOW its main thread's supervisor stack base
    // (0x01023b28, size 0x1000), and the DllLock's iOrder/iCleanup.iThread
    // are trashed exactly between the shim's ELoadLibrary enter and the
    // code-seg section -- the deep load path (FatReadPath, E32LoadDll,
    // e32run) overflows the 4 KiB supervisor stack downward.  Raise the
    // default to 8 KiB: enough headroom for the deep path (overflow < 1 KiB)
    // without the kernel-heap pressure 32 KiB stacks caused (loadershim12:
    // KERN-HEAP corruption at EFILE startup, before any shim activity).
    // xinit.cpp set the 4 KiB default during memory-model init, i.e. before
    // this point, so the assignment sticks for every user thread created
    // from here on.
    K::SupervisorThreadStackSize = 0x2000;
    KPrintf("KERN: supervisor thread stack size raised to 8KiB\r\n");
    GenuineBootSpawn();
    ShellSpawnFull();         // interactive console as genuine NThread
    }

void QemuVariantAsic::DebugOutput(TUint aChar)
    {
    char c = (char)(aChar & 0xFF);
    QemuUart::PutC(c);
    // VgaTeletype honours the console mode gate: kVram only at the boot text
    // prompt, plus the LFB mirror once a graphical app has switched VBE on.
    VgaTeletype(c);
    }

void QemuVariantAsic::Idle()
    {
    __asm__ __volatile__("sti; hlt");
    }

TInt QemuVariantAsic::MsTickPeriod()
    {
    // Genuine Asic::MsTickPeriod returns the MS tick period in MICROSECONDS:
    // the value goes straight into genuine NTimerQ::Init1 (cinit A::Init1 ->
    // Arm::Init1Interrupts), whose arg is also microseconds ("period %d us").
    // Returning 1 configured the NTick as 1us, which rescaled every timeout:
    // TTickQ's delta_us=delta*1 and ms conversions descaled by 1000, so
    // sleep_ms(1000) actually waited ~64ms (2^14-pow milliseconds pitfall:
    // 64 x 15625us collapse). All RTimer sleeps and read_line timeouts were
    // near-instant until this was set to 1000.
    return 1000;  // PIT programmed for 1000Hz in Init1 => 1000us per tick
    }

TUint32 QemuVariantAsic::NanoWaitCalibration()
    {
    // K::DoNanoWait loop iterations per microsecond-ish unit; emulated CPU is
    // slow, so keep waits short rather than accurate.
    return 10000;
    }

// --- CMOS RTC (MC146818): seconds since 2000-01-01 00:00:00 ---
static TInt CmosRead(TInt aReg)
    {
    Out8(0x70, (unsigned char)(aReg & 0x7F));  // bit7=0: NMI enabled
    return (TInt)In8(0x71);
    }

static void CmosWrite(TInt aReg, TInt aVal)
    {
    Out8(0x70, (unsigned char)(aReg & 0x7F));
    Out8(0x71, (unsigned char)aVal);
    }

static TInt Bcd(TInt aV) { return ((aV >> 4) * 10) + (aV & 0x0F); }

static TBool Leap(TInt aYear)  // full year, e.g. 2026
    { return (aYear % 4 == 0) && ((aYear % 100 != 0) || (aYear % 400 == 0)); }

static const TInt kMonthDays[12] =
    {31,28,31,30,31,30,31,31,30,31,30,31};

TInt QemuVariantAsic::SystemTimeInSecondsFrom2000(TInt& aTime)
    {
    // Wait for non-update, then snapshot all fields twice for consistency.
    for (int tries = 0; tries < 3; ++tries)
        {
        while (CmosRead(0x0A) & 0x80) { }
        TInt s1 = CmosRead(0x00), m1 = CmosRead(0x02), h1 = CmosRead(0x04);
        TInt d1 = CmosRead(0x07), mo1 = CmosRead(0x08), y1 = CmosRead(0x09);
        TInt c1 = CmosRead(0x32);
        TInt s2 = CmosRead(0x00), m2 = CmosRead(0x02), h2 = CmosRead(0x04);
        if (s1 != s2 || m1 != m2 || h1 != h2)
            continue;
        TBool bcd = !(CmosRead(0x0B) & 0x04);
        TInt sec = bcd ? Bcd(s1) : s1;
        TInt minute = bcd ? Bcd(m1) : m1;
        TInt hour = bcd ? Bcd(h1 & 0x7F) : (h1 & 0x7F);
        TInt day = bcd ? Bcd(d1) : d1;
        TInt mon = bcd ? Bcd(mo1) : mo1;
        TInt yr2 = bcd ? Bcd(y1) : y1;
        TInt cent = bcd ? Bcd(c1) : c1;
        TInt year = cent * 100 + yr2;
        if (year < 2000 || year > 2099 || mon < 1 || mon > 12 || day < 1 ||
            day > 31 || hour > 23 || minute > 59 || sec > 60)
            return KErrGeneral;
        TInt days = 0;
        for (TInt y = 2000; y < year; ++y)
            days += Leap(y) ? 366 : 365;
        for (TInt m = 1; m < mon; ++m)
            days += kMonthDays[m - 1] + ((m == 2 && Leap(year)) ? 1 : 0);
        days += day - 1;
        aTime = days * 86400 + hour * 3600 + minute * 60 + sec;
        return KErrNone;
        }
    return KErrGeneral;
    }

TInt QemuVariantAsic::SetSystemTimeInSecondsFrom2000(TInt aTime)
    {
    if (aTime < 0)
        return KErrArgument;
    TInt days = aTime / 86400;
    TInt rem = aTime % 86400;
    TInt hour = rem / 3600;
    rem %= 3600;
    TInt minute = rem / 60;
    TInt sec = rem % 60;
    TInt year = 2000;
    while (days >= (Leap(year) ? 366 : 365))
        { days -= Leap(year) ? 366 : 365; ++year; }
    TInt mon = 1;
    while (days >= kMonthDays[mon - 1] + ((mon == 2 && Leap(year)) ? 1 : 0))
        { days -= kMonthDays[mon - 1] + ((mon == 2 && Leap(year)) ? 1 : 0); ++mon; }
    TInt day = days + 1;
    // Hold update-in-progress while writing (status B bit 7).
    TInt b = CmosRead(0x0B);
    Out8(0x70, 0x8B);
    Out8(0x71, (unsigned char)(b | 0x80));
    CmosWrite(0x00, (sec / 10 << 4) | (sec % 10));
    CmosWrite(0x02, (minute / 10 << 4) | (minute % 10));
    CmosWrite(0x04, (hour / 10 << 4) | (hour % 10));
    CmosWrite(0x07, (day / 10 << 4) | (day % 10));
    CmosWrite(0x08, (mon / 10 << 4) | (mon % 10));
    CmosWrite(0x09, (((year % 100) / 10) << 4) | ((year % 100) % 10));
    CmosWrite(0x32, (((year / 100) / 10) << 4) | ((year / 100) % 10));
    Out8(0x70, 0x8B);
    Out8(0x71, (unsigned char)(b & ~0x80));
    return KErrNone;
    }

TInt QemuVariantAsic::VariantHal(TInt /*aFunction*/, TAny* /*a1*/, TAny* /*a2*/)
    {
    return KErrNotSupported;
    }

TPtr8 QemuVariantAsic::MachineConfiguration()
    {
    return TPtr8((TUint8*)&gMachineConfig, sizeof(gMachineConfig),
                 sizeof(gMachineConfig));
    }

// Shell `date` helper: RTC seconds since 2000, or -1 when unreadable.
extern "C" TInt QemuRtcSeconds()
    {
    TInt s = 0;
    if (gAsic.SystemTimeInSecondsFrom2000(s) != KErrNone)
        return -1;
    return s;
    }

// Shell `date ...` helper: set RTC; genuine Asic validates range.
extern "C" TInt QemuSetRtcSeconds(TInt aSeconds)
    {
    return gAsic.SetSystemTimeInSecondsFrom2000(aSeconds);
    }

// --- ROM variant entry points (called from P::CreateVariant path) ---
#include <kernel/kern_priv.h>

static SRamBank gRamBanks[2];

extern "C" TInt QemuVariantEntry(TInt /*aReason*/)
    {
    // SuperPage fields the genuine boot reads AFTER variant init (only
    // iActiveVariant is read before, and 0 is compatible with our images).
    TSuperPage& sp = TheSuperPage();
    QRomBlob* r = (QRomBlob*)::RomHeaderAddress;
    sp.iActiveVariant = 0;
    sp.iPrimaryEntry = (TLinAddr)&r->kernEntry;
    sp.iInitialHeapSize = kQemuInitialHeapSize;
    sp.iRamBase = 0;
    sp.iTotalRamSize = kQemuTotalRamSize;
    sp.iKernelLimit = kQemuKernDataAddress + kQemuKernRegionSize;
    sp.iRootDirList = (TLinAddr)&r->rootList;
    sp.iHwStartupReason = 0;
    gRamBanks[0].iBase = 0;
    gRamBanks[0].iSize = kQemuTotalRamSize;
    gRamBanks[1].iBase = 0;
    gRamBanks[1].iSize = 0;
    sp.iRamBootData = (TLinAddr)&gRamBanks[0];
    for (TUint i = 0; i < (TUint)KNumTraceMaskWords; ++i)
        sp.iDebugMask[i] = 0;
    sp.iDebugMask[0] = (1u << 1);  // KBOOT only: boot progress without scheduler chatter
    sp.iDebugMask[0] |= (1u << 31);  // KPANIC: the DMutex ordering-violation trace names both mutexes and orders
    return 0;  // aMode=0: no per-mode VariantInitialise calls
    }

extern "C" TAny* QemuVariantInitialise(TInt /*aMode*/)
    {
    return (TAny*)&gAsic;
    }
