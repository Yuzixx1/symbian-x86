/* Genuine EIKALERT/EIKSVUI DLL link layout.
   Same bases and section set as genuine/eikdlg/link_dll_eikdlg.ld: code at
   0x400000, data at 0x500000 so elf2e32/pack_multi accept the ELF, with C++
   static initialisers discarded (no crt runs them in the PE2 image). */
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
