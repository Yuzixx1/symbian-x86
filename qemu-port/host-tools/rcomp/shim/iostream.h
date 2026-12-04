/*
 * rcomp host-build shim: legacy <iostream.h>
 *
 * The genuine RCOMP sources were written against the pre-standard iostream
 * library, whose <iostream.h> dropped the stream names into the global
 * namespace. Modern libstdc++ only publishes them in std::, so this shim
 * re-exports exactly the names RCOMP uses.
 *
 * Port glue only -- no RCOMP logic lives here.
 */

#ifndef RCOMP_SHIM_IOSTREAM_H
#define RCOMP_SHIM_IOSTREAM_H

#include <iostream>
#include <iomanip>

using std::ios;
using std::istream;
using std::ostream;
using std::iostream;

using std::cin;
using std::cout;
using std::cerr;
using std::clog;

using std::endl;
using std::ends;
using std::flush;

using std::dec;
using std::hex;
using std::oct;

using std::setw;
using std::setfill;
using std::setprecision;
using std::setbase;

#endif // RCOMP_SHIM_IOSTREAM_H
