/* Genuine ESTOR.DLL link layout.

Same bases as ../link_dll.ld (code 0x400000, data 0x500000, so the PE2 packer
and tools/elf2e32.py accept the ELF), plus one addition copied from
../ecom/link_dll_ecom.ld: C++ static initialisers are DISCARDED.  The genuine
store sources emit .init_array for namespace-scope objects; this port has no
crt to run them and the PE2 image has no section to hold them, so they are
dropped here rather than silently misplaced.  Their targets still land in
.bss/.data and read back as their constant initialisers, which is what those
objects are. */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
    . = 0x00400000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) *(.genuine_exp) }
    . = 0x00500000;
    .data : { *(.data .data.*) }
    .bss : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : {
        *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*)
        *(.init_array) *(.fini_array) *(.ctors) *(.dtors)
    }
}
