// Port-layer shims for the genuine EWSRV E32 build.  These are NOT Symbian
// source: they supply the handful of symbols that genuine EWSRV would normally
// import from DOMAINCLI.DLL and EFSRV.DLL (the HAL client side moved to
// edisp_glue.cpp, which answers the display attributes from the VBE LFB).
// Our kernel loader supports only one DLL dependency (EUSER), so those small
// client sides are provided here.  Everything else is compiled unmodified
// from kernelhwsrv/.
#include <e32std.h>
#include <e32base.h>
#include <hal.h>
#include <f32file.h>
#include <domainmanager.h>

// -- Heap.  EWSRV allocates from the genuine EUSER thread heap: the loader's
//    entry veneer runs UserHeap::SetupThreadHeap (euseru.def:1360) at CPL3
//    before app_main, and that creates the RHeap from the process's own
//    iHeapSizeMin/iHeapSizeMax (4096/1048576 in this image's header) --
//    the same first-thread heap step the genuine kernel's RunThread performs.
//    There is deliberately no port allocator here: a private arena would be a
//    second, non-genuine heap, and a bump arena (free is a no-op) cannot serve
//    a server that runs indefinitely.  Everything below therefore forwards to
//    the genuine User::Alloc/User::Free (euseru.def 646/644), which resolve to
//    `RAllocator::AllocZ(Exec::Heap(), n)` on that heap.
//
//    Non-throwing, like the genuine C++ runtime's operator new: a NULL return
//    on exhaustion, never a Leave from inside an allocation.
void* operator new(unsigned int aSize)  { return User::Alloc((TInt)aSize); }
void operator delete(void* aPtr)        { User::Free(aPtr); }
void operator delete(void* aPtr, unsigned int) { User::Free(aPtr); }
void* operator new[](unsigned int aSize){ return User::Alloc((TInt)aSize); }
void operator delete[](void* aPtr)      { User::Free(aPtr); }

// -- HAL: we have no HAL.DLL.  HAL::Get/HAL::Set now live in edisp_glue.cpp:
//    the display attributes (EDisplay*) are answered from the QEMU VBE LFB
//    via the ScreenInfo bridge so the GENUINE edisp wd_generic.cpp compiles
//    unmodified; every other attribute still returns KErrNotSupported so
//    EWSRV skips the optional brightness/contrast/backlight paths.

// -- Domain manager client: no DOMAINSRV in this port; transitions are no-ops.
TInt RDmDomainManager::Connect()                                    { return KErrNone; }
void RDmDomainManager::Close()                                      { }
void RDmDomainManager::RequestSystemTransition(TPowerState, TRequestStatus& aStatus)
    { aStatus = KErrNone; }
void RDmDomainManager::RequestDomainTransition(TDmDomainId, TPowerState, TRequestStatus& aStatus)
    { aStatus = KErrNone; }

// -- File-server client subset used only by CNotifierManager::RegisterL() to
//    scan \system\tnotifiers\.  Returning KErrNotFound skips the scan cleanly.
TInt RFs::Connect(TInt)   { return KErrNone; }
void RFs::Close()         { }
TFindFile::TFindFile(RFs& aFs) : iFs(&aFs) { }
TInt TFindFile::FindWildByDir(const TDesC&, const TDesC&, CDir*&) { return KErrNotFound; }
TInt TFindFile::FindWild(CDir*&)                                  { return KErrNotFound; }
TParse::TParse() { }
TInt TParse::SetNoWild(const TDesC&, const TDesC*, const TDesC*) { return KErrNone; }
const TDesC& TParseBase::FullName() const { return TPtrC(0, 0); }
TPtrC TParseBase::DriveAndPath() const    { return TPtrC(0, 0); }
TPtrC TParseBase::NameAndExt() const      { return TPtrC(0, 0); }
TInt CDir::Count() const                  { return 0; }
const TEntry& CDir::operator[](TInt) const
    { static TEntry e; return e; }
