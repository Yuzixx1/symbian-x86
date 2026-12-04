// lbsposition.h -- PORT GLUE, not upstream source.
//
// The genuine <lbsposition.h> provider (Location Based Services) is absent
// from this tree.  aknQueryControl.h only needs the TPosition *type* for two
// IMPORT_C member declarations whose bodies live in AVKON, not in notifsrc;
// no LBS logic is invented here.  Import stubs are confined to this chunk's
// imports/inc/ and reported by tools/r1_genuine_aknnotify_test.py.
#ifndef __LBSPOSITION_H_PORT_STUB__
#define __LBSPOSITION_H_PORT_STUB__

class TPosition
    {
public:
    TPosition() {}
    };

#endif  // __LBSPOSITION_H_PORT_STUB__
