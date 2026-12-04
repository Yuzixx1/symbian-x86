/*
 * rcomp host-build shim: legacy <fstream.h>
 *
 * Same rationale as shim/iostream.h: the genuine sources expect the file
 * stream classes in the global namespace.
 *
 * Port glue only -- no RCOMP logic lives here.
 */

#ifndef RCOMP_SHIM_FSTREAM_H
#define RCOMP_SHIM_FSTREAM_H

#include <fstream>

using std::filebuf;
using std::fstream;
using std::ifstream;
using std::ofstream;

#endif // RCOMP_SHIM_FSTREAM_H
