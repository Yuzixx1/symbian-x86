// Port startup glue + minimal heap for the genuine EFILE.EXE build.
// app_main() is entered by user/start.S after the loader bound all PE2 EUSER
// imports; it installs an RAllocator-shaped bump allocator via fast exec 2,
// runs genuine static constructors, then enters the genuine sf_main.cpp E32Main.
// This is port glue only: no kernelhwsrv/ source is modified.
// gcc.h + the x86 variant header are normally force-included by
// f32_efsrv_build.py; include them here so genuine_build.compile_one (which
// has no -include support) sees the same SDK configuration as EFILE.A.
#include <gcc.h>
#include <variant/port_x86_rfile64_v1.hrh>
#include <e32std.h>
#include <e32debug.h>
#include <hal.h>
// Genuine partner headers of the file server this image is built from:
// f32file.h (RFs client, TDriveInfo), f32file_private.h (TLocalDriveMappingInfo,
// the type RFs::SetLocalDriveMapping takes) and f32fsys.h (CFileSystem, TDrive).
// The glue is compiled with the same flags and define set as the genuine F32
// sources (tools/genuine_build.py COMPILE_FLAGS, f32_efsrv_build.py CDEFS), so
// one object set sees one layout.
#include <f32fsys.h>
#include <f32file_private.h>

extern "C" int app_main(void);
extern "C" void process_exit(int) __attribute__((noreturn));
GLREF_C TInt E32Main();
// The genuine static constructors (none in this image today: its .init_array
// is empty; the bounds remain for any future source that adds one) are RUN by
// user/start.S's _start (weak __init_array_start/__init_array_end walk)
// before app_main -- the port-wide app-entry mechanism.  Do NOT walk them
// here as well: that would run every initialiser twice.
extern "C" void* __dso_handle = 0;
extern "C" void EfileInstallHeap(void);

// Exec::HeapSwitch(RAllocator*) -- fast exec 2 (number in EAX, arg in ECX).
extern "C" void ExecHeapSwitch(void*) __asm__("_ZN4Exec10HeapSwitchEP10RAllocator");

static char sHeap[8 * 1024 * 1024];
static unsigned sUsed = 0;

// ReAlloc must preserve the old contents: genuine RArray/RPointerArray growth
// calls it, and a bump allocator that just returns a fresh block silently
// empties the array (that lost CMediaWTCache::iPages and broke F32 dir reads).
// Store the payload size in an 8-byte header immediately before each block.
static const unsigned KPortHeapHeader = 8;
static void* QAlloc(void*, int aSize)
    {
    unsigned n = ((unsigned)aSize + 7u) & ~7u;
    if (!n || sUsed + KPortHeapHeader + n > sizeof(sHeap)) return 0;
    char* block = &sHeap[sUsed];
    *(unsigned*)block = n;
    sUsed += KPortHeapHeader + n;
    return block + KPortHeapHeader;
    }
static void QFree(void*, void*) { }   // bump heap: no reclamation
static void* QReAlloc(void*, void* aPtr, int aSize, int)
    {
    if (!aPtr) return QAlloc(0, aSize);
    const char* block = (const char*)aPtr - KPortHeapHeader;
    unsigned oldN = *(const unsigned*)block;
    unsigned n = ((unsigned)aSize + 7u) & ~7u;
    if (!n) return 0;
    void* fresh = QAlloc(0, aSize);
    if (!fresh) return 0;
    unsigned copy = oldN < n ? oldN : n;
    for (unsigned i = 0; i < copy; ++i)
        ((char*)fresh)[i] = ((const char*)aPtr)[i];
    return fresh;
    }
static int QAllocSize(void*, void* aPtr)
    {
    if (!aPtr) return 0;
    return (int)*((const unsigned*)((const char*)aPtr - KPortHeapHeader));
    }
static int QInt0(void*) { return 0; }
static int QInt1(void*, int) { return 0; }

// MAllocator::DebugFunction is vtable slot 8 (e32cmn.h:2630-2643: Alloc, Free,
// ReAlloc, AllocLen, Compress, Reset, AllocSize, Available, DebugFunction,
// Extension_).  Genuine sf_ldr.cpp:366 does
//     User::Allocator().MaxLength() -> DebugFunction(EGetMaxLength)
// to size the loader thread's max heap; returning 0 trips USER 111
// (EThrdHeapMaxLessThanMin) in RThread::Create.  Report the full bump heap.
enum { EPortDebugGetMaxLength = 49 };  // RAllocator::EGetMaxLength (e32cmn.h:2760)
static int QDebugFunction(void*, int aFunc, void*, void*)
    {
    if (aFunc == EPortDebugGetMaxLength) return (int)sizeof(sHeap);
    return 0;
    }
static void* sHeapVtable[10] = {
    (void*)QAlloc, (void*)QFree, (void*)QReAlloc,
    (void*)QInt0, (void*)QInt0, (void*)QAllocSize, (void*)QInt0,
    (void*)QInt1, (void*)QDebugFunction, (void*)QInt1,
};
struct TQAllocator { void* iVtable; } sQAllocator = { sHeapVtable };

// Switch through the genuine exported User::SwitchAllocator, not the raw
// fast-exec stub: the stub only updates the kernel thread's iAllocator, while
// genuine EUSER caches the heap user-side in LocalThreadData()->iHeap (see
// us_exec.cpp:2166-2171).  User::Allocator() reads that cache, so with the raw
// stub sf_ldr.cpp:365-366 queried the default heap (max length 0) and never
// reached this fake vtable.  SwitchAllocator updates both and is already a
// bound EUSER import, so the import count is unchanged.
extern "C" void EfileInstallHeap(void)
    {
    User::SwitchAllocator((RAllocator*)&sQAllocator);
    }

// The genuine sfile StartupThread calls User::SetCritical(ESystemCritical),
// then panics in this port because Z:\Sys\Bin\ESTART.EXE is not installed.
// A critical thread panic takes down the whole kernel (K::ESystemThreadPanic),
// so neutralize ONLY the criticality marker: the genuine thread may still
// panic, but its CLogon completes and the file server continues starting.
extern "C" void UserSetCriticalShim(int) __asm__("_ZN4User11SetCriticalENS_9TCriticalE");
extern "C" void UserSetCriticalShim(int) { }

// Diagnostics / port shim: the genuine startup thread panics in this port
// (no Z:\Sys\Bin\ESTART.EXE, no media drivers).  A panic in the file-server
// process takes down the whole kernel via ESystemThreadPanic, so log it and
// return instead; genuine code then continues with its error path.
extern "C" void UserPanicShim(const TDesC16&, int) __asm__("_ZN4User5PanicERK7TDesC16i");
extern "C" void UserPanicShim(const TDesC16&, int aReason)
    { RDebug::Printf("EFILE: port-shim User::Panic reason=%d\r\n", aReason); }

// __cxa_atexit comes from the host C++ runtime normally; no destructors are
// registered in this freestanding image, so a no-op is sufficient.
extern "C" int __cxa_atexit(void (*)(void*), void*, void*) { return 0; }

// HAL.DLL is not part of this single-DLL PE2 image; report unsupported.
TInt HAL::Get(HALData::TAttribute, TInt&) { return KErrNotSupported; }

void* operator new(unsigned int aSize) { return QAlloc(0, (int)aSize); }
void operator delete(void* aPtr) { QFree(0, aPtr); }
void operator delete(void* aPtr, unsigned int) { QFree(0, aPtr); }
void* operator new[](unsigned int aSize) { return QAlloc(0, (int)aSize); }
void operator delete[](void* aPtr) { QFree(0, aPtr); }

// System-drive invariant for the genuine session path.  Genuine
// RFs::GetSystemDriveChar() is compiled from EFSRV.A into this image (not an
// EUSER import): 'A' + RFs::GetSystemDrive().  GetSystemDrive() reads the
// P&S property (category KFileServerUidValue=0x100039e3, key
// KSystemDriveKey=0x10283049) and falls back to EDriveC ('C') whenever that
// read fails.  In this port the property is undefined and EFILE's secure ID
// (UID3 0x100000bf) is not the category, so RProperty::Define() returns
// KErrPermissionDenied (-46) -- no port-side write is possible or needed:
// the genuine fallback already makes CServerFs::NewSessionL build
// "C:\\Private\\<SID>\\".  Log the value once so gate runs can verify it.
extern "C" int EfileGetSystemDriveChar(void) __asm__("_ZN3RFs18GetSystemDriveCharEv");

static void EfileLogSystemDrive(void)
    {
    RDebug::Printf("EFILE: system drive char=%d ('%c')\r\n",
                   (int)EfileGetSystemDriveChar(),
                   (char)EfileGetSystemDriveChar());
    }

// ---------------------------------------------------------------------------
// x86 port shim: suppress genuine user-thread re-entry into app_main/E32Main.
//
// The genuine EKA2 x86 user-thread start path
// (kernelhwsrv/kernel/eka/kernel/x86/ckernel.cia:109-123) does NOT jump to the
// function passed to RThread::Create().  Instead it enters user mode at the
// process entry point: DCodeSeg::iEntryPtVeneer for the first thread, or
// DProcess::iReentryPoint for every later thread.  On a real Symbian build the
// EUSER entry veneer decodes the SThreadCreateInfo handed to it on the stack
// and calls the requested thread function.  This port's entry point is our own
// user/start.S -> app_main, which has no such dispatcher, so every
// RThread::Create() issued by the genuine startup code re-enters app_main.
//
// In EFILE that happens twice: InitLoader() (sf_ldr.cpp:367) creates the
// loader thread, and commonInitialize() (sf_main.cpp:517) creates the
// StartupThread.  Both re-entries ran E32Main() again; E32Main's
// ServerIsRunning() shortcut made them return 0 immediately, then start.S
// called process_exit(), tearing down the one real file-server instance and
// detaching its client sessions (F32CLIENT SessionPath r=-15, KErrServer-
// Terminated).  A trampoline that dispatches to the real thread function was
// tried and rejected: genuine EUSER TLS lives at absolute low addresses that
// are mapped supervisor-only, so a user-side dispatcher faults (#PF).  See
// docs/EFILE_GUARD_VS_TRAMPOLINE.md and AGENTS.md.
//
// Narrowest x86-only fix: exactly one app_main (the original process thread)
// runs the genuine E32Main.  Re-entrant threads return immediately so their
// Rendezvous()/Logon() complete with KErrNone, InitLoader() and commonInitialize()
// proceed, and the single genuine CServerFs installs its scheduler and stays
// alive.  No kernelhwsrv/ source is changed.
static volatile int sEfileAppMainOwner = 0;

// ---------------------------------------------------------------------------
// The local file system: install (loader slot) and bring-up (client thread).
//
// On a device the file system is added and the system drive mounted by the
// client that owns the drive map - ESTART's TFSStartup::LocalDriveInit
// (fileserver/estart/estart.cpp:2045) ->
//     RFs::SetLocalDriveMapping           (estart.cpp:273)
//     RFs::AddFileSystem("elocal")        (estart.cpp:1416)
//     RFs::MountFileSystem("elocal","fat",...)
// AddFileSystem needs an EFSRV session and a loaded library: the server side,
// TFsAddFileSystem::DoRequestL (sf_sys.cpp:309), takes the code-segment handle
// of an FSY that the loader thread loaded (sf_ldr.cpp ELoadFileSystem).  This
// port has no dispatchable loader thread (see the guard note above) and no
// ELOCAL.FSY, and the port's ESTART is a genuine binary whose EFSRV imports are
// link-time stubs, so those three client calls cannot happen.
//
// What replaces them is not a trampoline or a fake: the two port steps below
// are the two genuine server-side operations, run by the genuine code.
//
//   1. loader slot (this function): the FSY image is loaded resident by the
//      port kernel (variant/e32load.cpp PortLocalfsLoad: the genuine FAT32 file
//      system, fileserver/sfat32, built by
//      genuine/efile/localfs/build_local_fsy.py) and its factory handed here
//      through port exec 270 op 6.  Installing it is exactly the body of
//      TFsAddFileSystem::DoRequestL minus its CFsRequest plumbing: factory,
//      InstallFileSystem.  InitializeLocalFileSystem is deliberately NOT
//      called: genuine TFsAddFileSystem only calls it for a library named
//      ELOCAL.FSY, and CFileSystem::DefaultPath (sf_sys.cpp:118) panics with
//      ESysDefaultPathNotSupported for any other FSY.
//
//   2. local drive client (EfilePortClient below): the same two RFs requests
//      ESTART would make - the drive map, then the mount - issued from inside
//      the file server process with the genuine EFSRV client code this image
//      links (EFSRV.A) and served by the genuine server-side handlers on the
//      file server's own main thread.
//
// The file system keeps its own genuine name, "FAT" (CFatFileSystem::Install,
// sl_fsy.cpp:48); the mount request carries the name read back from the
// installed object, so no port constant can disagree with it.
extern "C" int PortCtlOp(int aOp, int aArg);

// CFileSystem::Install + registration in the file server's FileSystems
// container (sf_sys.cpp:277-325 - the body TFsAddFileSystem::DoRequestL calls).
// Not declared by any header in this tree, so declared here with the genuine
// signature (RLibrary is RHandleBase: one handle, 0 when there is no DLibrary).
TInt InstallFileSystem(CFileSystem* aSys, RLibrary aLib);

// Genuine drive table (sfile/sf_dat.cpp:33: TDrive TheDrives[KMaxDrives]).
// sf_std.h is not on this translation unit's include path, but TDrive itself
// comes from the genuine f32fsys.h above, so the array is addressed with the
// genuine element size.
extern TDrive TheDrives[];

// The installed file system and its genuine name ("FAT", CFatFileSystem::
// Install in sfat32/sl_fsy.cpp).  The mount request below carries the file
// system's own name, read back from the object, not a port constant.
static CFileSystem* volatile sPortLocalFs = 0;
static TName sPortLocalFsName;

static void EfileInstallLocalFs()
    {
    static volatile int sDone = 0;
    if (__sync_lock_test_and_set(&sDone, 1))
        return;
    // The create thread's allocator must be the port one before any genuine
    // F32 allocation happens (InitLoader's caller has already switched the
    // main thread; a re-entrant thread starts with EUSER's default heap).
    EfileInstallHeap();
    // Port exec 270 op 6: load the local-media FSY resident and return its
    // factory, CreateFileSystem (export 1 of the genuine FSY image).
    int factory = PortCtlOp(6, 0);
    if (factory <= 0x1000)
        {
        RDebug::Printf("EFILE: local FSY factory unavailable (%d)\r\n",
                       (int)factory);
        PortCtlOp(5, 0);
        return;
        }
    CFileSystem* fs = ((CFileSystem* (*)())factory)();
    if (!fs)
        {
        RDebug::Printf("EFILE: FSY CreateFileSystem failed\r\n");
        PortCtlOp(5, 0);
        return;
        }
    // Hand the FS object to the genuine installer.  The library handle is 0:
    // the port has no DLibrary object for a ROM-resident FSY, and
    // CFileSystem::SetLibrary only stores it for a later RemoveFileSystem.
    RLibrary lib;
    TInt r = InstallFileSystem(fs, lib);
    sPortLocalFsName = fs->Name();
    RDebug::Printf("EFILE: local FSY install (genuine file system) r=%d, "
                   "name length=%d\r\n", (int)r,
                   (int)sPortLocalFsName.Length());
    if (r == KErrNone)
        sPortLocalFs = fs;
    PortCtlOp(5, r == KErrNone ? 1 : 0);
    }

// ---------------------------------------------------------------------------
// Port file-server client thread: the genuine local-drive bring-up.
//
// On a device the local drives are brought up by the client that owns the drive
// map - ESTART's TFSStartup::LocalDriveInit (fileserver/estart/estart.cpp:2045):
//
//   TFSStartup::SetFServLocalDriveMapping  -> RFs::SetLocalDriveMapping
//        (estart.cpp:273; the server side is LocalDrives::SetDriveMappingL,
//         sfile/sf_local.cpp:151, which builds the drive->local-drive map and
//         connects the TBusLocalDrive to the LDD)
//   TFSStartup::MountFileSystem            -> RFs::MountFileSystem
//        (estart.cpp:1401/1416; the server side is TFsMountFileSystem::
//         DoMountFsInitialise + TDrive::CheckMount over the mounted FSY)
//
// Both requests are plain EFSRV client calls, and the port's ESTART cannot make
// them: it is a genuine binary whose EFSRV imports were link-time stubs in
// genuine/estart_eshell (no !Loader library handle, no EFSRV code).  The port
// therefore makes the same two genuine requests from inside the file server
// process - same EFSRV client code (EFSRV.A is linked into this image), same
// TFsMessage opcodes, same server-side handlers, dispatched on the file
// server's own main thread, which is what the drive thread affinity and the
// iMapping/iLocalDrives state require.
//
// Nothing here invents a drive, a file system or a mount: the drive is the
// ELOCD LDD/PDD stack of genuine/elocd, the file system is the genuine FAT32
// FSY, and the mount is TDrive::CheckMount -> CFatMountCB::MountL reading the
// real FAT32 volume.
//
// Threading: this thread is created by the loader slot below.  It blocks in
// RFs::Connect until the file server's main thread leaves commonInitialize()
// and enters CActiveSchedulerFs::Start(), which is exactly when sessions start
// being serviced - so it can never hold up the main thread it depends on.
static TInt EfilePortClient(TAny*)
    {
    EfileInstallHeap();
    RFs fs;
    TInt r = fs.Connect();
    RDebug::Printf("EFILE: local drive client RFs::Connect r=%d\r\n", (int)r);
    if (r != KErrNone)
        {
        PortCtlOp(7, (TInt)r);
        return r;
        }

    // Genuine ESTART default mapping (estart.cpp:231 DefaultLocalDrives):
    // local drive 0 is C:.  genuine/elocd/elocd_port.cpp registers exactly one
    // local drive (media HAL iRegisteredDriveBitmask = 1 << 0); every other
    // entry is KDriveInvalid, as ESTART leaves unregistered drives.
    TLocalDriveMappingInfoBuf mapBuf;
    TLocalDriveMappingInfo& map = mapBuf();
    for (TInt i = 0; i < KMaxLocalDrives; ++i)
        map.iDriveMapping[i] = KDriveInvalid;
    map.iDriveMapping[0] = EDriveC;
    map.iOperation = TLocalDriveMappingInfo::EWriteMappingsAndSet;
    r = fs.SetLocalDriveMapping(mapBuf);
    RDebug::Printf("EFILE: RFs::SetLocalDriveMapping(local drive 0 -> C:, "
                   "commit) r=%d\r\n", (int)r);

    // Mount the installed file system on C:, synchronously, exactly as
    // ESTART asks for its local drive (aSync = ETrue: this file server has no
    // drive thread, and Z: is synchronous for the same reason).
    const TName fsy = sPortLocalFsName;
    const TInt m = fs.MountFileSystem(fsy, EDriveC, ETrue);
    const TBool mounted = (m == KErrNone) && TheDrives[EDriveC].IsMounted();
    RDebug::Printf("EFILE: RFs::MountFileSystem(installed FSY, C:, sync) "
                   "r=%d, TDrive::IsMounted=%d\r\n", (int)m, (int)mounted);

    // -----------------------------------------------------------------------
    // Z: has no ROM volume in this port; restore its genuine unmounted state.
    //
    // Genuine createAllL (sfile/sf_main.cpp:226-234, compiled into this image
    // from the read-only kernelhwsrv tree) installs CRom and binds it to Z:
    // with KDriveAttRom|KDriveAttInternal under __EPOC32__.  On a device that
    // describes a real ROM volume.  Here the synthetic ROM at 0x24c020 is
    // only enough for the loader; there is no ROM directory content for
    // CRomMountCB, and no mount object is established for Z:.  A bound but
    // unmounted Z: makes every Z: probe try an automatic mount via
    // TDrive::CheckMount -> MountFileSystem, and a synchronous probe from
    // CEikonEnv/QFile (RFs::DriveList + RFs::Drive(Z:) in particular) can
    // wait on that mount without ever being completed.
    //
    // Put Z: back in the genuine unmounted state its constructor already
    // uses (sf_drv.cpp:110: iFSys=NULL, iAtt=0).  Genuine TDrive::CheckMount
    // then returns KErrNotReady at sf_drv.cpp:197-198 and genuine
    // TDrive::DriveInfo reports EMediaNotPresent at sf_drv.cpp:891-895,
    // both immediately.  No file-server handler is stubbed and no
    // filesystem content is invented: this only removes a binding that
    // cannot be honoured in this port.
    TheDrives[EDriveZ].Lock();
    TheDrives[EDriveZ].GetFSys() = NULL;
    TheDrives[EDriveZ].SetAtt(0);
    TheDrives[EDriveZ].UnLock();
    RDebug::Printf("EFILE: Z: genuine unmounted state (iFSys=0, att=0); "
                   "CheckMount=KErrNotReady\r\n");
    // [MOUNTDIAG]: one marker carrying everything a failed mount is diagnosed
    // from - the mount result itself, the drive state it left behind, the file
    // system name the request carried, and whether this image ever installed a
    // file system at all.  A mount that returns KErrArgument with installed=0
    // means the FSY is not registered (the local FSY blob failed to load, see
    // e32load.cpp PortLocalfsLoad); installed=1 with r=-6 points at the drive
    // side instead.  The name is packed 4 chars to a word so no %S formatter is
    // needed in the kernel printf.
    TUint32 nameHex = 0;
    for (TInt k = 0; k < 4 && k < fsy.Length(); ++k)
        nameHex = (nameHex << 8) | (TUint32)fsy[k];
    RDebug::Printf("[MOUNTDIAG] rfs.mount(C:,sync) r=%d mounted=%d "
                   "driveC.isMounted=%d fs.installed=%d fsy.nameLen=%d "
                   "fsy.name=%08x drvMap.r=%d KErrArgument=%d\r\n",
                   (int)m, (int)mounted, (int)TheDrives[EDriveC].IsMounted(),
                   sPortLocalFs ? 1 : 0, (int)fsy.Length(), nameHex,
                   (int)r, (int)KErrArgument);
    fs.Close();
    PortCtlOp(7, (TInt)m);
    return m;
    }

static TInt EfilePortClientEntry(TAny* aArg)
    {
    // Not reached through this entry point in the port (a created thread
    // re-enters app_main, see the guard above); kept so the created thread has
    // a well formed genuine entry.
    return EfilePortClient(aArg);
    }

// sf_std.h (not on this include path) defines KHeapMinSize=0x1000; the genuine
// StartupThread is created with it in sf_main.cpp:517.
enum { KPortClientHeapSize = 0x1000 };

static void EfileStartPortClient()
    {
    RThread t;
    const TInt r = t.Create(_L("FsLocalDriveInit"), EfilePortClientEntry,
                            KDefaultStackSize, KPortClientHeapSize,
                            KPortClientHeapSize, 0);
    RDebug::Printf("EFILE: local drive client thread create r=%d\r\n", (int)r);
    if (r == KErrNone)
        {
        t.Resume();
        }
    t.Close();   // the thread keeps running; the handle is only for Resume()
    }

// Genuine loader thread body (sf_ldr.cpp:306).  GLDEF_C expands to nothing,
// so the symbol has C++ linkage; sf_ldr.o is in the EFILE core objects.
TInt LoaderThread(TAny*);

extern "C" int app_main(void)
    {
    static volatile int sReentrantSlots = 0;
    if (__sync_lock_test_and_set(&sEfileAppMainOwner, 1))
        {
        const int slot = __sync_add_and_fetch(&sReentrantSlots, 1);
        EfileInstallHeap();
        if (slot == 1)
            {
            // Genuine LoaderThread / CServerLoader publishing !Loader is not
            // run here: on this port it races process creation (FBSERV heap
            // chunk PTEs lose U/S and #PF).  WSERV's keymap load is handled by
            // the port-owned patched ky_tran.cpp instead.
            EfileInstallLocalFs();
            EfileStartPortClient();
            return 0;
            }
        if (slot == 2)
            {
            // The genuine startup thread (commonInitialize -> StartupThread).
            // The main thread waits for it to exit (CLogon) before it enters
            // the scheduler, so it must not issue a session request here.
            RDebug::Printf("EFILE: re-entrant app_main slot 2 (startup slot): "
                           "main thread waits on this thread\r\n");
            return 0;
            }
        RDebug::Printf("EFILE: re-entrant app_main slot %d (local drive "
                       "client)\r\n", slot);
        EfilePortClient(0);
        return 0;
        }
    EfileInstallHeap();
    EfileLogSystemDrive();
    RDebug::Printf("EFILE: genuine file server starting\r\n");
    TInt r = E32Main();
    RDebug::Printf("EFILE: E32Main returned %d\r\n", (int)r);
    process_exit(r);
    return (int)r;
    }
