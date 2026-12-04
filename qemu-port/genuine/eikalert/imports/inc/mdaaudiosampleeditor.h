// mdaaudiosampleeditor.h -- PORT GLUE, not upstream source.
//
// The genuine Media Server sample-editor header is not part of this
// workspace's package set (no mdf/ tree here), but eikkeysoundserver.h
// includes it and uses MMdaObjectStateChangeObserver (the sample-player
// callback interface; its genuine home is the mda common headers).  Bodies
// are link stubs -- nothing is played on this port.
#ifndef __MDAAUDIOSAMPLEEDITOR_H_STUB__
#define __MDAAUDIOSAMPLEEDITOR_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Sample-player state-change callback (MDA). */
class MMdaObjectStateChangeObserver
    {
public:
    virtual void MoscoStateChangeEvent(CBase* aObject, TInt aPreviousState,
                                       TInt aCurrentState,
                                       TInt aErrorCode) = 0;
protected:
    virtual ~MMdaObjectStateChangeObserver() {}
    };

#endif
