/* qmutex.h -- PORT SUBSTITUTE for the Qt mutex classes.  Single-threaded
 * port: lock/unlock record nothing. */
#ifndef __CACLIENT_SHIM_QMUTEX_H__
#define __CACLIENT_SHIM_QMUTEX_H__

class QMutex
    {
public:
    QMutex() {}
    void lock() {}
    void unlock() {}
    bool tryLock() { return true; }
    };

class QMutexLocker
    {
public:
    QMutexLocker(QMutex*) {}
    ~QMutexLocker() {}
    void unlock() {}
    };

#endif // __CACLIENT_SHIM_QMUTEX_H__
