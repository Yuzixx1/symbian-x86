# qemu-port/genuine/uiklaf

Resource-only chunk for the UIKON laf layer (uiklaf): the genuine read-only
upstream sources in
`upstream-symbian/oss.FCL.sf.mw.classicui/uifw/uiklaf/resource`
compiled with the host `rcomp` into E32-consumable resource files:

| source        | NAME | outputs in `obj/`            |
|---------------|------|------------------------------|
| EIKCORE.RSS   | EIK  | eikcore.rsc / eikcore.rsg    |
| EIKPRIV.RSS   | EIPV | eikpriv.rsc / eikpriv.rsg    |

EIKPRIV.RSS `#include <eikcore.rsg>`, so EIKCORE is compiled first and this
chunk's `obj/` leads the include path.

Pipeline: the proven rcomp flow of `genuine/avkon/build_avkon.py`
(`generate_rsg`) — gcc -E pre-pass (rcomp has no preprocessor), then
`host-tools/rcomp/build/rcomp -u`, which runs `uidcrc` to write the 16-byte
UID header.  Include paths reuse the avkon chunk's casefold include tree
(`genuine/avkon/inc`, `genuine/avkon/imports/inc`,
`genuine/uikon/imports/inc`) and `avkon_localised_texts_api/loc`
READ-ONLY; nothing outside `genuine/uiklaf/` is written.

The `__WINS__` branch of EIKPRIV.RSS is left undefined on purpose: this
port targets the hardware timeout values, like the rest of the genuine
chunks.

Build:
```
python3 genuine/uiklaf/build_uiklaf.py
```

The script self-verifies: UID1 0x101f4a6b, UID2 0, UID3 the NAME-derived
offset value (EIK 0xf3b, EIPV 0x19bd6), the uidcrc CRC recomputed via
`tools/mke32.uid_checksum`, every .rsg id inside its file's offset-value
space, R_EIK_TBUF_NUDGE_CHARS (0xf3b065) present in eikcore.rsc (offset
table index 0x064, 'm.' text), known-string content spot-checks, and the
.rsg #define lines identical to the reference copies committed upstream in
`commonuisupport/uilaf/resource` (the OSS rcomp emits the #define lines
without that file's doxygen "Resource type" comments).
