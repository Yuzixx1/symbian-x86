/* Genuine hsapplicationlauncher EXE link layout.
   Same bases and section set as ../link_exe.ld (code 0x400000, data 0x500000,
   the elf2e32.py / pack_multi.py contract), plus one addition inherited from
   genuine/homescreen/link_homescreen.ld: C++ static initialisers are
   DISCARDED.  The genuine launcher's namespace-scope const objects
   (_LIT_SECURITY_POLICY_C1 policies in hsapplicationlauncher.cpp) would emit
   .init_array entries; this port has no crt to run them and the PE2 image has
   no section to hold them, so they are dropped here rather than silently
   misplaced.  Their storage still lands in .bss/.data and reads back
   zero-initialised, which matches a zeroed TSecurityPolicy fail policy. */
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
