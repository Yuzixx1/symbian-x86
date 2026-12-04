/* hal_shims.cpp -- port substitutes for HAL.DLL.  NOT Symbian source.
 *
 * The image itself is built from the genuine HAL sources (hal/src/hal_main.cpp,
 * hal/src/userhal.cpp plus the halcfg.pl output in genuine/hal/gen/); this file
 * only supplies the four symbols those sources call that a resident HAL.DLL on
 * this port cannot import from EUSER.DLL.  Everything else the HAL sources need
 * -- User::Panic(650), UserSvr::HalFunction(1213, 2005), TPtr8::TPtr8(819),
 * TBufBase8::TBufBase8(1473), TVersion::TVersion(1356) -- is a real PE2 import
 * slot bound against kernelhwsrv/kernel/eka/bx86gcc/euseru.def at load time.
 *
 *   substitute                    why not the genuine EUSER body
 *   ----------                    ----------------------------
 *   User::Alloc / User::Free      euseru.def does export them (646, 644), but
 *                                 EUSER's body goes through the calling
 *                                 thread's RAllocator, which this port's
 *                                 kernel installs for no user thread: the call
 *                                 dereferences NULL.  HAL::GetAll() is the one
 *                                 genuine caller (hal_main.cpp:105, one SEntry
 *                                 array of ENumHalAttributes entries), so a
 *                                 small static arena keeps the genuine loop
 *                                 alive.  Same choice and same reason as
 *                                 genuine/hal/hal_glue.cpp and
 *                                 genuine/providers/imports/port_shims.cpp.
 *
 *   RProperty::Define / Set / Get genuine bodies (euseru.def 1981, 1444, 1438)
 *                                 are pure forwarders to Exec::Property*
 *                                 (euser/us_property.cpp:94,284,406) and the
 *                                 port kernel nk/ implements no property
 *                                 service at all -- grep 'Property' over
 *                                 nk/*.cpp and variant/*.cpp finds none.  A
 *                                 real import would therefore answer every
 *                                 HAL::Get on a settable attribute with an
 *                                 error, which sends hal_main.cpp:59-67 into
 *                                 HalInternal::InitialiseData() and then into
 *                                 __ASSERT_ALWAYS(...Panic(EGetPropFailed)) at
 *                                 first use.  WSERV's first use is
 *                                 HAL::Get(HALData::EKeyboardIndex)
 *                                 (nonnga/SERVER/EVENT.CPP:227), i.e. it would
 *                                 panic while starting up.  The in-image table
 *                                 below keeps the genuine ReadWord/WriteWord
 *                                 paths (hal_main.cpp:53-88) intact.
 */
#include <e32std.h>
#include <e32property.h>

/* ---- heap: HAL::GetAll's SEntry array --------------------------------
   The only genuine caller is hal_main.cpp:105, which asks for
   max_devices * ENumHalAttributes * sizeof(SEntry) -- 107 entries, under 1 KiB
   for the single screen this port has.  8 KiB is that with room to spare and
   keeps HAL.DLL's BSS small: every resident provider's data+BSS is carved from
   one 512 KiB arena in e32load.cpp (KPortResidentDataMax), so this image must
   not spend 64 KiB of it. */
static unsigned char sArena[8 * 1024];
static unsigned sArenaUsed;

TAny* User::Alloc(TInt aSize)
	{
	if (aSize <= 0)
		return NULL;
	unsigned need = ((unsigned)aSize + 3u) & ~3u;
	if (sArenaUsed + need > sizeof(sArena))
		return NULL;
	void* p = sArena + sArenaUsed;
	sArenaUsed += need;
	return p;
	}

void User::Free(TAny* /*aCell*/) {}

/* ---- properties: KUidSystemCategory / KUidHalPropertyKeyBase+i -------- */
/* One entry per settable HAL attribute plus headroom for the attributes
   hal_main.cpp's InitialiseData() defines (ENumHalAttributes keys). */
struct THalProp
	{
	TUint iKey;
	TInt  iValue;
	TBool iSet;
	};
static THalProp sProps[128];

static THalProp* PropFind(TUint aKey)
	{
	for (TInt i = 0; i < (TInt)(sizeof(sProps) / sizeof(sProps[0])); ++i)
		if (sProps[i].iSet && sProps[i].iKey == aKey)
			return &sProps[i];
	return NULL;
	}

static THalProp* PropAlloc(TUint aKey)
	{
	for (TInt i = 0; i < (TInt)(sizeof(sProps) / sizeof(sProps[0])); ++i)
		if (!sProps[i].iSet)
			{
			sProps[i].iKey = aKey;
			sProps[i].iValue = 0;
			sProps[i].iSet = ETrue;
			return &sProps[i];
			}
	return NULL;
	}

TInt RProperty::Define(TUid /*aCategory*/, TUint aKey, TInt /*aAttr*/,
					   const TSecurityPolicy& /*aReadPolicy*/,
					   const TSecurityPolicy& /*aWritePolicy*/,
					   TInt /*aPreallocate*/)
	{
	if (PropFind(aKey))
		return KErrAlreadyExists;
	return PropAlloc(aKey) ? KErrNone : KErrNoMemory;
	}

TInt RProperty::Set(TUid /*aCategory*/, TUint aKey, TInt aValue)
	{
	THalProp* p = PropFind(aKey);
	if (!p)
		p = PropAlloc(aKey);
	if (!p)
		return KErrNoMemory;
	p->iValue = aValue;
	return KErrNone;
	}

TInt RProperty::Get(TUid /*aCategory*/, TUint aKey, TInt& aValue)
	{
	THalProp* p = PropFind(aKey);
	if (!p)
		return KErrNotFound;
	aValue = p->iValue;
	return KErrNone;
	}
