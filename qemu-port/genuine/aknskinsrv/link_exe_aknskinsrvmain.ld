/* Genuine AKNSKINSRVMAIN.EXE link layout.
   Same as ../link_exe.ld (the loader-visible EXE layout: code 0x400000, data
   0x500000) with C++ static initialisers discarded for the same reason as the
   DLL link scripts (no crt in this port, no PE2 section for them), and the
   export pad kept out -- AknSkinSrv.exe exports nothing (no deffile statement
   in AknSkinSrvMain.mmp; the port loader rejects exports on non-DLL images). */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
    . = 0x00400000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) }
    . = 0x00500000;
    .data : { *(.data .data.*) }
    .bss : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : {
        *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*)
        *(.init_array) *(.fini_array) *(.ctors) *(.dtors) *(.genuine_exp)
    }
}
