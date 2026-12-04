/* Genuine EIKSRVS.EXE link layout.
   Same as ../link_exe.ld (the loader-visible EXE layout: code 0x400000, data
   0x500000) with C++ static initializers discarded for the same reason as
   the DLL link script (no crt in this port, no PE2 section for them), and
   the export pad kept out -- eiksrvs.exe exports nothing (no deffile
   statement in EIKSRVS.MMP; the port loader rejects exports on non-DLL
   images). */
ENTRY(_start)

SECTIONS
{
    . = 0x400000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) }
    . = 0x500000;
    .data : { *(.data .data.*) }
    .bss  : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : {
        *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*)
        *(.init_array) *(.fini_array) *(.ctors) *(.dtors) *(.genuine_exp)
    }
}
