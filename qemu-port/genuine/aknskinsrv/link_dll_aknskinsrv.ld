/* Genuine AKNSKINSRV DLL link layout.
   Same bases and section set as ../link_dll.ld (code 0x400000, data 0x500000,
   so elf2e32/pack_multi accept the ELF), plus one addition: C++ static
   initialisers are DISCARDED.  The genuine units compiled into this image
   (tfxconfigparser's namespace-scope literals, cenrepnotifyhandler's vtables)
   emit .init_array; this port has no crt to run them and the PE2 image has no
   section to hold them, so they are dropped here rather than silently
   misplaced -- the same choice genuine/aplist/link_dll_aplist.ld makes. */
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
