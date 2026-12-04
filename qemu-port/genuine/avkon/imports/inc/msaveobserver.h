// msaveobserver.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  APPARC's
// save-observer interface is not exported by this workspace (its APPARC.H
// only forward-declares it); the definition below gives the surface
// eikdoc.h/CEikDocument and AvKon's document classes need.
#ifndef __AK_MSAVEOBSERVER_SUBSTITUTE_H__
#define __AK_MSAVEOBSERVER_SUBSTITUTE_H__
#include <e32std.h>
class MSaveObserver
    {
public:
    enum TSaveType
        {
        ESaveIfPossible = 0,
        ENoSave,
        };
    virtual void SaveL(TSaveType aSaveType) = 0;
    virtual void SaveUIL() = 0;
    virtual void Reserved1() = 0;
    virtual void Reserved2() = 0;
protected:
    virtual ~MSaveObserver();
    };
#endif
