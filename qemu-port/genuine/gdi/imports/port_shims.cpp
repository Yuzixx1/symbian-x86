// port_shims.cpp -- x86/PC port glue for the genuine gdi/bitgdi/fbscli build.
//
// NOT Symbian source.  Two things live here: a heap, because the port installs
// no thread allocator, and the path/file-scan helpers that upstream would get
// from ESTOR/BAFL (absent from this tree).
//
//  1. operator new/delete over a static arena.  The port kernel does not
//     install an RAllocator on user threads, so EUSER.DLL's User::Alloc
//     dereferences a NULL thread allocator; genuine EWSRV solved this the same
//     way (genuine/ewsrv/ewsrv_shims.cpp).  EUSER.DLL exports no
//     operator new/delete at all.
//
//  2. The TParse/TDriveUnit/CDir subset that CPrinterDevice's scanning code
//     calls, plus the file queries that report KErrNotFound -- which is
//     exactly how that code skips an absent \\system.ini / .rsc file.
//
//     The file-server SESSION is deliberately NOT here: RFs::Connect,
//     RFs::Close, RFs::GetSystemDrive and RFs::GetSystemDriveChar are not
//     defined in this file any more, so they resolve to the genuine EFSRV
//     client (build_gdi.py lists "efsrv" in PROVIDER_DEFS,
//     kernelhwsrv/userlibandfileserver/fileserver/eabi/efsrvu.def).  A stub
//     "Connect returns KErrNone" is not a harmless default: FBSCLI's
//     RFbsSession::Connect() takes the DoAlloc path, believes it has a file
//     server, and RFbsSession::DoConnect then calls RFs::ShareProtected on a
//     session handle that was never created -- ExecHandler::SessionShare ->
//     K::ObjectFromHandle(0, ESession) -> KERN-EXEC 0 (EBadHandle).  Binding
//     the genuine RFs makes Connect fail closed instead when no file server
//     answers (SESSION.CPP:153 returns the error and the caller is not
//     called), and ShareProtected only ever runs on a session that exists.
//     RFile::Open/Close/Read/Seek/TransferToServer stay below as a matched
//     pair of stubs: with Open reporting KErrNotFound there is no handle for
//     a genuine Close to act on.
#include <e32std.h>
#include <e32base.h>
#include <f32file.h>
#include <hal.h>

// -- 1. heap -----------------------------------------------------------------
static char   sArena[256 * 1024];
static unsigned sArenaUsed = 0;

static void* ArenaAlloc(unsigned aSize)
	{
	unsigned n = (aSize + 7u) & ~7u;
	if (!n || sArenaUsed + n > sizeof(sArena))
		return 0;
	void* p = &sArena[sArenaUsed];
	sArenaUsed += n;
	return p;
	}

void* operator new(unsigned int aSize)              { return ArenaAlloc(aSize); }
void* operator new[](unsigned int aSize)            { return ArenaAlloc(aSize); }
void operator delete(void*)                         { }
void operator delete(void*, unsigned int)           { }
void operator delete[](void*)                       { }
void operator delete[](void*, unsigned int)         { }

// -- 2. EFSRV client subset --------------------------------------------------
_LIT(KE32MissingExportCategory,"E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KE32MissingExportCategory,aOrdinal);
	}
TDriveUnit::TDriveUnit(TInt aDrive) : iDrive(aDrive) {}
TDriveName TDriveUnit::Name() const
	{
	TDriveName n;
	n.Append(static_cast<TUint>(TText('A'+iDrive)));
	n.Append(static_cast<TUint>(TText(':')));
	return n;
	}

TInt RFs::Att(const TDesC&,TUint&) const { return KErrNotFound; }
TInt RFs::GetDir(const TDesC&,TUint,TUint,CDir*& aList) const
	{
	aList = 0;
	return KErrNotFound;
	}

TParseBase::TParseBase() {}
TParse::TParse() {}
TInt TParse::Set(const TDesC&,const TDesC*,const TDesC*) { return KErrNotFound; }
TInt TParse::SetNoWild(const TDesC&,const TDesC*,const TDesC*) { return KErrNotFound; }
const TDesC& TParseBase::FullName() const { return KNullDesC; }
TDes& TParse::NameBuf() { return iNameBuf; }
const TDesC& TParse::NameBufC() const { return iNameBuf; }

TInt CDir::Count() const { return 0; }
TEntry::TEntry() {}
TEntry::TEntry(const TEntry& aEntry) : iName(aEntry.iName) {}
const TEntry& CDir::operator[](TInt) const
	{
	static const TEntry entry;
	return entry;
	}

// -- 3. DLL thread-local storage --------------------------------------------
// Genuine implementation: kernelhwsrv/kernel/eka/euser/epoc/up_dll_tls.cpp,
// which keys its thread-local slot on MODULE_HANDLE -- the loaded module's
// image address.  EUSER's x86-GCC export list (bx86gcc/euseru.def ordinals
// 1232/1237/1210) exports the UserSvr::Dll*Tls primitives but not these
// wrappers, and a statically-linked PE2 image in this port has no module
// handle to hand them, so the wrappers are bound directly to the genuine
// UserSvr entry points with this image's own UID3 as the key -- the same
// recipe as genuine/wserv/imports/port_shims.cpp (WS32), genuine/ecom and
// genuine/featmgr.
//
// The key has to be per-image: UserSvr::DllSetTls signs the thread's
// RArray<STls> on STls::iHandle (kernelhwsrv/kernel/eka/euser/epoc/arm/
// uc_data.cpp), so only one slot can exist per handle value in a thread.
//
// A bare static slot, which stood here before, is neither per-thread nor
// per-process: resident DLL data is one arena, so every process that had
// FBSCLI.DLL loaded read whichever RFbsSession* was written last -- WSERV's.
// The fixture's CFbsBitmap::Create then used a session handle belonging to
// WSERV's handle table and died in KERN-EXEC 0 (EBadHandle).  Keying on the
// FBS client's own UID3 gives each thread its own slot again, as on hardware.
//
// 0x10003A15 is FBSCLI.DLL's UID3 (FBSCLI.MMP), the only image built from
// this file that keeps per-thread state: sfbs/SESSION.CPP holds RFbsSession*.
// GDI.DLL (0x10003B15) and BITGDI.DLL (0x10003B18) compile this file too and
// call no Dll::Tls in this tree; if one ever does it needs its own key, since
// two images cannot share one handle slot.  Unique against ECOM (0), WS32
// (0x10003B21) and FEATMGR (0x10005A2B).
static const TInt KPortModuleKey = 0x10003A15;   // FBSCLI.DLL UID3

TAny* Dll::Tls()
	{
	return UserSvr::DllTls(KPortModuleKey);
	}

TInt Dll::SetTls(TAny* aPtr)
	{
	return UserSvr::DllSetTls(KPortModuleKey, aPtr);
	}

void Dll::FreeTls()
	{
	UserSvr::DllFreeTls(KPortModuleKey);
	}

// -- 4. HAL ----------------------------------------------------------------
// There is no HAL.DLL in this port (genuine EWSRV answers the display
// attributes from the VBE LFB in genuine/ewsrv/edisp_glue.cpp).  Clients built
// here get KErrNotSupported, which makes them fall back to their defaults.
TInt HAL::Get(HALData::TAttribute,TInt& aValue)
	{
	aValue = 0;
	return KErrNotSupported;
	}

// -- 5. file-server client calls used by font/bitmap file loading -----------
TInt RFile::Open(RFs&,const TDesC&,TUint) { return KErrNotFound; }
TInt RFile::Replace(RFs&,const TDesC&,TUint) { return KErrNotFound; }
void RFile::Close() { }
TInt RFile::Read(TDes8&,TInt) const { return KErrNotFound; }
TInt RFile::Seek(TSeek,TInt&) const { return KErrNotFound; }
TInt RFile::TransferToServer(TIpcArgs&,TInt,TInt) const { return KErrNotFound; }
TUint8* RFs::IsFileInRom(const TDesC&) const { return 0; }
