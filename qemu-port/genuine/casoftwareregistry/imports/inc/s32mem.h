/* s32mem.h -- PORT SUBSTITUTE (owned by genuine/casoftwareregistry).
 * The unmodified casoftwareregistry sources include <s32mem.h> directly
 * (caprogresscanner.cpp) and through the genuine cautils.h template
 * members, whose non-dependent names need the stream classes declared
 * complete enough to parse.  No translation unit in this component
 * instantiates a stream, and the genuine estor runtime is absent from this
 * workspace, so the declarations carry inert inline bodies; if a future
 * genuine source in this component names a stream class, the substitute
 * must grow that surface -- never an invented runtime. */
#ifndef __CASOFTWAREREGISTRY_S32MEM_H__
#define __CASOFTWAREREGISTRY_S32MEM_H__

#include <e32base.h>

class MStreamBuf;
class CBufFlat;

class RWriteStream
    {
public:
    RWriteStream() {}
    void CommitL() {}
    void Close() {}
    };

class RBufWriteStream : public RWriteStream
    {
public:
    RBufWriteStream() {}
    RBufWriteStream(CBufFlat& aBuf, TInt aExpandSize = 0x1000)
        { (void)aBuf; (void)aExpandSize; }
    };

class RReadStream
    {
public:
    RReadStream() {}
    void Close() {}
    };

class RBufReadStream : public RReadStream
    {
public:
    RBufReadStream() {}
    RBufReadStream(const CBufFlat& aBuf, TInt aPos = 0)
        { (void)aBuf; (void)aPos; }
    };

class RDesReadStream : public RReadStream
    {
public:
    RDesReadStream(const TDesC8& aDes) { (void)aDes; }
    };

class RDesWriteStream : public RWriteStream
    {
public:
    RDesWriteStream(TDes8& aDes) { (void)aDes; }
    };

#endif // __CASOFTWAREREGISTRY_S32MEM_H__
