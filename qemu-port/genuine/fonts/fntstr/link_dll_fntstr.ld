/* Genuine FNTSTR.DLL link layout.
   Same bases and section set as ../../link_dll.ld (code 0x400000, data
   0x500000, so pack_multi/tools/e32read.py accept the ELF), plus one addition:
   C++ static initialisers are DISCARDED.  The genuine font-store sources emit
   .init_array for namespace-scope objects (FNTBODY/FNTSTORE/linkedfonts);
   this port has no crt to run them and the PE2 image has no section to hold
   them, so they are dropped here rather than silently misplaced.  The same
   choice genuine/ecom/link_dll_ecom.ld and genuine/aplist make for their
   genuine sources, and genuine/fonts/fntstr's test asserts no .init_array. */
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
