// mmf/common/mmfcontrollerpluginresolver.h -- PORT SUBSTITUTE.
//
// Only the reset-and-destroy cleanup push template is needed by the
// unmodified contentstorage sources; the genuine MMF controller-plugin
// framework is not in this workspace.
#ifndef __HS_MMFCONTROLLERPLUGINRESOLVER_H__
#define __HS_MMFCONTROLLERPLUGINRESOLVER_H__

#include <e32base.h>

template <class T>
void CleanupResetAndDestroyPushL(T& aRef);

namespace MMF
    {
    template <class T>
    class CleanupResetAndDestroy
        {
    public:
        static void PushL(T& aRef)
            {
            CleanupStack::PushL(TCleanupItem(&ResetAndDestroy, &aRef));
            }
    private:
        static void ResetAndDestroy(TAny* aPtr)
            {
            static_cast<T*>(aPtr)->ResetAndDestroy();
            static_cast<T*>(aPtr)->Close();
            }
        };
    }

template <class T>
void CleanupResetAndDestroyPushL(T& aRef)
    {
    MMF::CleanupResetAndDestroy<T>::PushL(aRef);
    }

#endif // __HS_MMFCONTROLLERPLUGINRESOLVER_H__
