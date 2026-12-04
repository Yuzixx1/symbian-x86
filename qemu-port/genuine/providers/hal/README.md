# Genuine HAL provider: `genuine/build/HAL.DLL`

The resident `hal` provider that the genuine (non-NGA) window server imports
from. `variant/e32load.cpp` binds a PE2 import block's provider by normalising
the DLL name it carries (`ResidentKeyFromImportName`) and reading
`\<KEY uppercased>.DLL` from the boot volume, so a key of `hal` needs a file
named exactly `HAL.DLL`. Without it WSERV dies with
`provider hal unavailable r=-1`.

```
python3 genuine/providers/hal/build_hal.py              # build + verify
python3 genuine/providers/hal/build_hal.py --compile-only  # symbols only
python3 tools/r1_genuine_hal_provider_test.py           # the gate (no QEMU)
```

## What comes from where (all read-only)

| item | source |
|---|---|
| exports | `kernelhwsrv/halservices/hal/eabi/halu.def` — the EABI/gcc def, already Itanium-mangled, so every line maps 1:1 to an ELF symbol |
| sources | `hal/src/hal_main.cpp`, `hal/src/userhal.cpp` |
| tables | `genuine/hal/gen/{hal_values,hal_config}.cpp` — the `halcfg.pl` output for the x86/PC variant (`config_qemu.hcf` + `values_qemu.hda`), produced by the HAL+DM chunk |
| UIDs | `hal/src/hal_lib.mmp` (0x1000008d 0x100039e8); `eabi_hal_gcc_lib.mmp` `LINKAS hal.dll` |

`hal_lib.mmp` is what `bld.inf` builds (an implib) and `eabi_hal_gcc_lib.mmp` is
the EABI implib that links as `hal.dll`; `eabi/halu.def` is its export list.
`bx86/halu.def` is deliberately unused: its duplicate export names (`?Get`
twice, `?Set` twice) cannot be expressed positionally without an alias table.

## Exports: positional, six slots

`HAL::Get(TAttribute,TInt&)` (1), `HAL::Set(TAttribute,TInt)` (2),
`HAL::GetAll(TInt&,SEntry*&)` (3), `HAL::Get(TInt,TAttribute,TInt&)` (4),
`HAL::Set(TInt,TAttribute,TInt)` (5), `HalInternal::InitialValue` (6, the
`DATA 428` slot, a `TInt[ENumHalAttributes]` array the linker folds into
rodata). Slot *k* is `halu.def` line *k*'s symbol — verified against the linked
ELF by the builder and again from the image bytes by the gate. Ordinal 6 is
width 484 bytes here (4×121) rather than the distribution's 428: the E32 export
table stores offsets only, and this source drop has more attributes.

The four slots genuine WSERV imports are 1, 2, 4 and 5 — derived by the gate
from `genuine/wserv/obj/wserv_*.o` undefined symbols, not hardcoded.

## Imports: real EUSER ordinals, three substitutes

Six slots, one block, bound by the resident EUSER at load time:
`User::Panic` 650, `TPtr8::TPtr8` 819, `UserSvr::HalFunction` 1213 and 2005,
`TVersion::TVersion` 1356, `TBufBase8::TBufBase8` 1473.

`imports/hal_shims.cpp` replaces three things the genuine EUSER bodies cannot
provide on this port, each with the reason next to it in the source:
`User::Alloc`/`User::Free` (EUSER's bodies dereference the calling thread's
allocator, which this kernel installs for no user thread) and
`RProperty::Define`/`Set`/`Get` (pure forwarders to `Exec::Property*`, and
`nk/` + `variant/` implement no property service, so a real import would send
`HAL::Get` on a settable attribute into
`__ASSERT_ALWAYS(...Panic(EGetPropFailed))` at WSERV's first
`HAL::Get(HALData::EKeyboardIndex)`).

The image's data+BSS is 9760 bytes; every resident provider's data+BSS comes
from one 512 KiB arena (`KPortResidentDataMax`), so the arena in the shim is
8 KiB — `HAL::GetAll`'s `SEntry` array is under 1 KiB for one screen.

## Overlap

`genuine/providers/build_providers.py --module hal` builds the same image from
the same sources and lands it at the same path. This builder is the one that
owns the `hal` directory; either produces an image the gate above accepts.
