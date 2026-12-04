/* Genuine APSTART DLL link layout.
   Same bases and section set as ../aplist/link_dll_aplist.ld (code 0x400000,
   data 0x500000, so elf2e32/pack_multi accept the ELF), plus the same discard
   of C++ static initialisers -- apstart.cpp has no namespace-scope objects, but
   the discard is kept so the layout stays identical to the other genuine DLL
   chunks in this tree. */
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
