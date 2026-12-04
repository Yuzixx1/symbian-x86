/* Port-layer exec stub: Exec::HeapSwitch(RAllocator*) -- fast exec 2.
   Genuine EUSER.DLL does not export this; the port kernel supplies exec 2. */
.section .text
.globl _ZN4Exec10HeapSwitchEP10RAllocator
.type _ZN4Exec10HeapSwitchEP10RAllocator, @function
_ZN4Exec10HeapSwitchEP10RAllocator:
    mov $2, %eax
    mov 4(%esp), %ecx
    int $0x20
    ret
.size _ZN4Exec10HeapSwitchEP10RAllocator, .-_ZN4Exec10HeapSwitchEP10RAllocator

/* Port-layer exec stub: the port control exec (genuine slow exec slot 270,
   reused by variant/e32load.cpp:PortTrapExecInstall; kernelhwsrv/ is never
   edited).  This is the same two-argument slow-exec inlet the port's other
   ring-3 hooks use: EAX = 270, ECX = op, EDX = arg, int 0x21.  The file server
   uses it to tell the port loader that the genuine local-media file system is
   installed (genuine/efile/efile_glue.cpp:EfileInstallLocalFs). */
.globl PortCtlOp
.type PortCtlOp, @function
PortCtlOp:
    mov $270, %eax
    mov 4(%esp), %ecx
    mov 8(%esp), %edx
    int $0x21
    ret
.size PortCtlOp, .-PortCtlOp

/* Export-directory pad for the file server image.
   A genuine EFILE.EXE exports the file system API (fileserver/eabi/efileu.def,
   326 ordinals) so that FSY modules can bind their "efile" import block against
   it; a file system inherits CFileSystem/CMountCB/CFileCB/TDrive from the file
   server and calls its base implementations.  This port's file server image is
   built without an export directory, so genuine/efile/patch_efile_exports.py
   stamps one into this pad after the link, using EFILE.elf's own symbol table.
   The pad lives inside .text (link_efile.ld keeps *(.genuine_exp) there), which
   is where pack_multi.py requires an export directory to be. */
.section .genuine_exp,"a",@progbits
.balign 4
.globl _genuine_export_base
_genuine_export_base:
.space 4 * 326

/* Fail-closed target for efileu.def ordinals this port's file server does not
   emit: the RTTI type_info slots (_ZTI*, absent because every image here is
   built -fno-rtti) and the plugin request helpers, which are not linked into
   this file server.  No file system module in this tree imports any of them
   (genuine/efile/patch_efile_exports.py checks that against the FSY image and
   fails the patch if it ever stops being true), so the slot is never called -
   and if it ever is, UD2 names the fault instead of returning a fake success. */
.section .text,"ax",@progbits
.globl _port_efile_export_stub
.type _port_efile_export_stub, @function
_port_efile_export_stub:
    ud2
.size _port_efile_export_stub, .-_port_efile_export_stub
.section .note.GNU-stack,"",@progbits
