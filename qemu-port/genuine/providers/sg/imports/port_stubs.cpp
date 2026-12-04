/* port_stubs.cpp -- the only non-Symbian code in SG.DLL.
 *
 * NOT Symbian source.  The three genuine sgresource_sw.mmp sources link
 * entirely against EUSER exports (33 slots: RPointerArrayBase, RChunk,
 * RMutex, RBusLogicalChannel, UserHeap, RLibrary, User::Panic/SafeInc/SafeDec,
 * memmove ...), so no allocator or operator new substitute is needed here --
 * unlike HAL.DLL/WSGRAPHICDRAWER.DLL, whose genuine code calls User::Alloc on
 * a thread with no allocator.  Two things are needed instead:
 *
 *   SgRunStaticConstructors  sgdriver.cpp defines `XSgDriverPls gPls;` whose
 *                            constructor is `iError = iMutex.CreateLocal()`,
 *                            and every export takes gPls.iMutex, so it must
 *                            run before the first export body.  A resident DLL
 *                            is only relocated and bound by the port loader
 *                            (variant/e32load.cpp:755 ResidentLoad), so the
 *                            generated export veneers call this once on the
 *                            way in.  .init_array is folded into .data by
 *                            link_sg_dll.ld.
 *
 *   E32MissingExportTrap     Target of the generated trap stubs for the
 *                            SgExtension export slots (ordinals 15..19), whose
 *                            code is a KEXT: sgextension.cpp / sgresource.cpp
 *                            include <kernel/kern_priv.h> -> <nklib.h>, which
 *                            this userland include set has no copy of.
 *                            User::Panic is a genuine EUSER export (ordinal
 *                            650) SG imports anyway, so a caller of such a
 *                            slot panics with the ordinal it asked for instead
 *                            of landing in unrelated code.
 */
#include <e32std.h>
#include <e32base.h>

// Genuine static initialisers, folded into .data by link_sg_dll.ld.
extern "C" void (*__init_array_start)(void);
extern "C" void (*__init_array_end)(void);

static TBool sSgStaticsDone = EFalse;

extern "C" void SgRunStaticConstructors()
	{
	if (sSgStaticsDone)
		{
		return;
		}
	sSgStaticsDone = ETrue;
	for (void (**f)(void) = &__init_array_start; f != &__init_array_end; ++f)
		{
		(*f)();
		}
	}

_LIT(KE32MissingExportCategory,"E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KE32MissingExportCategory,aOrdinal);
	}
