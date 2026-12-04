// Port answers for the parts of the platform the GENUINE font & bitmap server
// (FBSERV.E32) expects to find in HAL.DLL / ECOM, neither of which exists in
// this port.
//
// The server itself is compiled UNMODIFIED from
// fbs/fontandbitmapserver/sfbs (see ../build_fbs.py).  It only asks HAL two
// things -- how much RAM exists (EPOCHEAPSIZE/memory-pressure accounting in
// FBSTOP.CPP:81 and PILE.CPP:79) and the page size (PILE.CPP:56) -- so those
// are answered here from the port's known 64 MB guest machine; every other HAL
// attribute is KErrNotSupported, which is what the genuine code already
// tolerates (it leaves the attribute at its default).
//
// ECOM is deliberately inert: the rasteriser plugin resolver in FBSTOP.CPP
// lists implementations and, finding none, keeps the built-in software path
// (the same behaviour as a stock ROM without an OOGM plugin).  No .rsc/resource
// resolution is attempted because the port has no rcomp-produced registry.
//
// Note: this file must not contain file-scope objects that need dynamic
// initialisation -- the port's DLL/EXE loader runs no .init_array, and
// ../build_fbs.py fails the build if one appears.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>
#include <hal.h>

// 64 MB is the QEMU guest RAM the gate images boot with (see
// tools/r1_*_test.py "-m 64").  Reported as RAM so the pile allocator's
// thresholds match the machine instead of failing.
static const TInt KPortRamInBytes = 64 * 1024 * 1024;
static const TInt KPortPageSizeInBytes = 4096;

TInt HAL::Get(HAL::TAttribute aAttribute, TInt& aValue)
    {
    switch (aAttribute)
        {
    case HALData::EMemoryRAM:
        aValue = KPortRamInBytes;
        return KErrNone;
    case HALData::EMemoryRAMFree:
        aValue = KPortRamInBytes / 2;
        return KErrNone;
    case HALData::EMemoryPageSize:
        aValue = KPortPageSizeInBytes;
        return KErrNone;
    case HALData::EMemoryROM:
        aValue = 0;
        return KErrNone;
    default:
        return KErrNotSupported;
        }
    }

TInt HAL::Set(HAL::TAttribute /*aAttribute*/, TInt /*aValue*/)
    { return KErrNotSupported; }

TInt HAL::Get(TInt /*aDeviceNumber*/, HAL::TAttribute aAttribute, TInt& aValue)
    { return HAL::Get(aAttribute, aValue); }

TInt HAL::Set(TInt /*aDeviceNumber*/, HAL::TAttribute aAttribute, TInt aValue)
    { return HAL::Set(aAttribute, aValue); }
