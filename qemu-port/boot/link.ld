/* link.ld — QEMU i386 link for the Phase 2 bridge (and Phase 3 kernel).
 * Load address 1M matches QEMU -kernel ELF convention and QEMU_KERNEL_LOAD.
 * .multiboot MUST stay inside the first 8KiB of the image (Multiboot §3.1.1).
 */
OUTPUT_FORMAT("elf32-i386")
OUTPUT_ARCH(i386)
ENTRY(_mb_entry)

BASE = 0x100000;

SECTIONS
{
    . = BASE;
    .multiboot : {
        KEEP(*(.multiboot))
    }
    .text : {
        *(.text.entry)
        *(.text .text.*)
    }
    .rodata : {
        *(.rodata .rodata.*)
    }
    .data : {
        *(.data .data.*)
    }
    /* Phase 9: static constructors (TScheduler, TheTimerQ, TDfc members).
     * GCC16 emits .init_array; our entry never ran them (win32crt covers only
     * the legacy __CTOR_LIST__). Kept + walked by QemuRunStaticCtors. */
    .init_array : {
        PROVIDE(__init_array_start = .);
        KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*) .init_array*));
        PROVIDE(__init_array_end = .);
    }
    .bss : {
        *(.bss .bss.* COMMON)
        /* End of the kernel image's static data; guarded below because the
         * resident-data arena (sResidentData, KResidentDataArena) is sized from
         * KPortMaxResidents and grows downwards into the gap before the kernel
         * data region at 0x1000000. */
        __bss_end = .;
    }

    /* Resident-DLL arena: sResidents + sResidentData live ABOVE the kernel heap
     * chunk's maximum window and below the 0x2000000 user pool.  The SvHeap
     * chunk is fixed at 0x1000000 with init 0x54000 / max 0x114000 ("Created
     * SvHeap chunk, addr 01000000, init size 00054000 max size 00114000"), so
     * the base must be >= 0x1114000: below it the kernel heap hands out cells
     * inside the resident images, and PdInit's U/S lock (kernel heap/data =
     * supervisor) would demote resident DLL code that ring 3 executes.  It must
     * also stay low enough that the whole fixed arena ends below 0x2000000.
     * NOLOAD: QEMU RAM is zero at boot, the file carries no content.
     *
     * BUDGET (unified image pool layout; the ASSERTs at the end of this file
     * enforce it): window 0x1114000..0x2000000 = 0xEEC000 (15,646,720 bytes).
     * Measured link order (ld packs by alignment, not source order):
     * sLongKeys (768) + sPoolUsed (4) at 0x1114000..0x1114304, then the
     * 4096-aligned unified image pool sImagePool (KPortImagePool = 0xD9BD00,
     * 14,269,696 bytes) at 0x1115000..0x1ED2D00, then sResidents
     * (KPortMaxResidents = 56 table entries x 22,592 bytes,
     * KPortResidentExpMax = 5632 = 1,265,152 bytes) ending at __residents_end
     * 0x1FE5B00 with 107,264 bytes to spare under the 0x2000000 user pool.
     * (44 = 38 + EIKALERT + 5: the closure filled all 38 slots and
     * EIKSRVUI.DLL's first RLibrary::Load then aborted KErrOverflow at its
     * eikalert provider with every IAT slot still raw - the #UD at 0x28f.
     * The 6 extra 22,592-byte entries are paid for by the pool's matching
     * 0x22000 reduction, so the spare space is unchanged in shape.
     * 44 -> 56 in PHASE-19: the genuine FORM.DLL provider binding pulled
     * FORM + LINEBREAK + TAGMA in and the on-demand CLOCKA / EIKALERT /
     * EIKSRVUI loads then failed KErrOverflow (-9) the same way; the 12
     * further 22,592-byte entries (271,104 B = 0x42300) are likewise paid
     * for by the pool's matching 0x42300 reduction, spare unchanged.)
     * The pool serves every resident image - normal and oversized alike - by
     * bump allocation with per-image tail reclaim (see variant/e32load.cpp):
     * the staged set needs ~9.4 MB of it worst case (57 normal images
     * ~3,315,000 B exact + 5 oversized ~6,050,816 B exact: EUSER 412,104,
     * AVKON 1,045,648, EIKCOCTL 477,292, CDLENGINE 2,146,360, 10281F13
     * 1,955,324, all 4096-rounded).  Because the per-slot image arrays are
     * gone, a slot now costs only its table entry, and the count is bounded
     * by the pool maths, not by 270,336-byte image buffers: keeping
     * KPortMaxResidents at 38 with the former sImages[38][0x42000] +
     * 0x3C0000 arena layout left no room for the 10281F13.DLL plug-in the
     * status pane loads.  sResidentData is NOT part of this section (it lands
     * in .bss, guarded by __bss_end): the fixed 0x980000 arena leaves
     * 5,215,460 bytes of .bss headroom up to the 0x1000000 kernel data
     * region. */
    .residents 0x1114000 (NOLOAD) : {
        __residents_start = .;
        *(.residents)
        __residents_end = .;
    }

    /* Phase 8 Step 2: MSVC-underscore bridge. atomics.cia __redir__
     * emits `jmp _X' (MSVC mangling); on ELF the bodies are `__X'.
     * Aliases only — atomics.cia untouched. */
    PROVIDE(___e32_atomic_store_rel32 = __e32_atomic_store_rel32);
    PROVIDE(___e32_atomic_swp_ord32 = __e32_atomic_swp_ord32);
    PROVIDE(___e32_atomic_cas_ord32 = __e32_atomic_cas_ord32);
    PROVIDE(___e32_atomic_add_ord32 = __e32_atomic_add_ord32);
    PROVIDE(___e32_atomic_and_ord32 = __e32_atomic_and_ord32);
    PROVIDE(___e32_atomic_ior_ord32 = __e32_atomic_ior_ord32);
    PROVIDE(___e32_atomic_xor_ord32 = __e32_atomic_xor_ord32);
    PROVIDE(___e32_atomic_axo_ord32 = __e32_atomic_axo_ord32);
    PROVIDE(___e32_atomic_tau_ord32 = __e32_atomic_tau_ord32);
    PROVIDE(___e32_atomic_tas_ord32 = __e32_atomic_tas_ord32);
    PROVIDE(___e32_atomic_store_rel16 = __e32_atomic_store_rel16);
    PROVIDE(___e32_atomic_swp_ord16 = __e32_atomic_swp_ord16);
    PROVIDE(___e32_atomic_cas_ord16 = __e32_atomic_cas_ord16);
    PROVIDE(___e32_atomic_add_ord16 = __e32_atomic_add_ord16);
    PROVIDE(___e32_atomic_and_ord16 = __e32_atomic_and_ord16);
    PROVIDE(___e32_atomic_ior_ord16 = __e32_atomic_ior_ord16);
    PROVIDE(___e32_atomic_xor_ord16 = __e32_atomic_xor_ord16);
    PROVIDE(___e32_atomic_axo_ord16 = __e32_atomic_axo_ord16);
    PROVIDE(___e32_atomic_tau_ord16 = __e32_atomic_tau_ord16);
    PROVIDE(___e32_atomic_tas_ord16 = __e32_atomic_tas_ord16);
    PROVIDE(___e32_atomic_store_rel8 = __e32_atomic_store_rel8);
    PROVIDE(___e32_atomic_swp_ord8 = __e32_atomic_swp_ord8);
    PROVIDE(___e32_atomic_cas_ord8 = __e32_atomic_cas_ord8);
    PROVIDE(___e32_atomic_add_ord8 = __e32_atomic_add_ord8);
    PROVIDE(___e32_atomic_and_ord8 = __e32_atomic_and_ord8);
    PROVIDE(___e32_atomic_ior_ord8 = __e32_atomic_ior_ord8);
    PROVIDE(___e32_atomic_xor_ord8 = __e32_atomic_xor_ord8);
    PROVIDE(___e32_atomic_axo_ord8 = __e32_atomic_axo_ord8);
    PROVIDE(___e32_atomic_tau_ord8 = __e32_atomic_tau_ord8);
    PROVIDE(___e32_atomic_tas_ord8 = __e32_atomic_tas_ord8);
    PROVIDE(___e32_atomic_store_rel64 = __e32_atomic_store_rel64);
    PROVIDE(___e32_atomic_swp_ord64 = __e32_atomic_swp_ord64);
    PROVIDE(___e32_atomic_cas_ord64 = __e32_atomic_cas_ord64);
    PROVIDE(___e32_atomic_add_ord64 = __e32_atomic_add_ord64);
    PROVIDE(___e32_atomic_and_ord64 = __e32_atomic_and_ord64);
    PROVIDE(___e32_atomic_ior_ord64 = __e32_atomic_ior_ord64);
    PROVIDE(___e32_atomic_xor_ord64 = __e32_atomic_xor_ord64);
    PROVIDE(___e32_atomic_axo_ord64 = __e32_atomic_axo_ord64);
    PROVIDE(___e32_atomic_tau_ord64 = __e32_atomic_tau_ord64);
    PROVIDE(___e32_atomic_tas_ord64 = __e32_atomic_tas_ord64);
    /* Freestanding ctor anchor for win32crt.h constructStatics (empty: BSS zeros). */
    PROVIDE(__CTOR_LIST__ = .);
    /* MSVC-vs-Itanium hardcoded calls inside x86 .cia files: the asm strings
     * carry MSVC-era double-underscore names, GCC defines single-underscore.
     * Aliases only — .cia sources untouched. */
    PROVIDE(__ZN10TScheduler9QueueDfcsEv = _ZN10TScheduler9QueueDfcsEv);
    PROVIDE(__ZN11NThreadBase4ExitEv = _ZN11NThreadBase4ExitEv);
    PROVIDE(__ZN11NThreadBase21CallUserModeCallbacksEv = _ZN11NThreadBase21CallUserModeCallbacksEv);
    _end = .;

    /* Exported for the Phase-3 ResetEntry port + debuggers */
    __qemu_load_base = BASE;
    __qemu_handoff_sym = qemu_handoff;

    /* Fail the link instead of the boot.  .residents is NOLOAD, so an oversized
     * arena is emitted silently and would sit on top of the 0x2000000 user pool,
     * corrupting every guest process at run time.  If this asserts, lower
     * KPortImagePool (the unified resident image pool in variant/e32load.cpp)
     * - see the budget above.  The old KPortMaxResidents /
     * KPortResidentImgMax knobs no longer bind: with per-image tail reclaim a
     * slot costs only its 22,592-byte table entry, so the resident count is
     * effectively limited by the pool maths, not by fixed image buffers. */
    ASSERT(__residents_end <= 0x2000000,
           ".residents overruns the 0x2000000 user pool: lower KPortMaxResidents or KPortResidentImgMax (budget in boot/link.ld)")

    /* Same guard for the resident data arena: sResidentData (= KPortMaxResidents
     * * 0x40000) lives in .bss and must end below the 0x1000000 kernel data
     * region, or SvHeap hands out cells inside the resident data run. */
    ASSERT(__bss_end <= 0x1000000,
           ".bss (resident data arena) reaches the 0x1000000 kernel data region: lower KPortMaxResidents")
}
