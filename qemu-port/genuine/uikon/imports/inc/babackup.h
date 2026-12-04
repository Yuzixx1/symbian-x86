// babackup.h -- PORT GLUE, not upstream source.
//
// BAFL backup/restore session wrapper: while a backup runs, an application must
// not open files for writing.  EIKON's error resolver holds one.  Declarations
// only; bodies are link stubs (no backup session is ever present).
#ifndef __BABACKUP_H_STUB__
#define __BABACKUP_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <f32file.h>

/** Notified when a backup/restore starts or completes (BAFL). */
class MBackupObserver
	{
public:
	virtual void BackupStateChangedL(TInt aState);
	};

/** Backup/restore state as seen by an application (BAFL). */
class CBaBackupSessionWrapper : public CBase
	{
public:
	enum TFileLockFlags
		{
		EFailIfBackupInProgress = 0x01,
		EIgnoreBackupInProgress = 0x02,
		};

	IMPORT_C static CBaBackupSessionWrapper* NewL();
	IMPORT_C static CBaBackupSessionWrapper* NewLC();
	~CBaBackupSessionWrapper();

	IMPORT_C TInt RegisterFileL(RFile& aFile, TFileLockFlags aFlags);
	IMPORT_C TInt RegisterFileL(RFile& aFile, TInt aFlags);
	IMPORT_C TInt RegisterFileL(TUint aFileId, TFileLockFlags aFlags);
	IMPORT_C void CloseFile(RFile& aFile);
	IMPORT_C TInt RegisterFileL(const TDesC& aFileName, MBackupObserver& aObserver);
	IMPORT_C void DeregisterFile(const TDesC& aFileName);
	IMPORT_C void DeregisterFile(const TDesC& aFileName, MBackupObserver& aObserver,
	                             TBool aBackupStateChanged = EFalse);
	IMPORT_C void DeregisterFile(TUint aFileId, MBackupObserver& aObserver);
	IMPORT_C void CloseFile(TUint aFileId);
	IMPORT_C TBool IsBackupActive();
	IMPORT_C void BackupStartedL();
	IMPORT_C void BackupCompletedL();
	IMPORT_C void RestoreStartedL();
	IMPORT_C void RestoreCompletedL();
	IMPORT_C TInt MoverNotifyAll();

private:
	TInt iReserved[8];
	};

#endif // __BABACKUP_H_STUB__
