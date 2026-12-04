/* AknLayoutByteCodes.h -- OWNED build-input stub for the genuine
 * AknLayout2Scalable.DLL build (genuine/aknlayout2scalable/).
 *
 * The upstream build generates this header during the CDL decode compile
 * (layouts/aknlayout2/group/gencode.cmd flow); it is not checked into the
 * source tree, so no genuine copy exists anywhere in this port.  The
 * unmodified src/AknLayout2Scalable.cpp includes it after defining
 *   #define AKNLAYOUT_DEFINE_BYTECODE(name,byte) const TUint8 name = byte;
 * so this header must consist purely of AKNLAYOUT_DEFINE_BYTECODE lines.
 *
 * The values are a self-consistent local mapping: the byte-coded layout
 * data decoded at runtime is produced by the same CDL toolchain
 * generation that reads this header, so producer and consumer always
 * agree.  The decode switch only requires the five opcodes named in
 * src/AknLayout2Scalable.cpp to be distinct.
 */
#ifndef AKNLAYOUTBYTECODES_H
#define AKNLAYOUTBYTECODES_H

AKNLAYOUT_DEFINE_BYTECODE(KByteEmpty, 0x00)
AKNLAYOUT_DEFINE_BYTECODE(KByteP1,    0x01)
AKNLAYOUT_DEFINE_BYTECODE(KByteP2,    0x02)
AKNLAYOUT_DEFINE_BYTECODE(KByteWord,  0x03)
AKNLAYOUT_DEFINE_BYTECODE(KByteLong,  0x04)

#endif /* AKNLAYOUTBYTECODES_H */
