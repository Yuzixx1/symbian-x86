// elocd_port.cpp — port local-drive stack for the genuine EFSRV path.
//
// The genuine local-drive subsystem is three layers:
//
//   EFSRV/F32 (TBusLocalDrive, RLocalDrive)      user side, in !FileServer
//     -> ELOCD  "LocDrv" LDD                     kernel side, genuine source
//          kernelhwsrv/kernel/eka/drivers/locmedia/locmedia.cpp
//     -> a media PDD ("Media.*")                 kernel side, hardware specific
//     -> the disk controller                     variant/qemu_ata.cpp
//
// EFILE's StartupThread is the normal owner of that stack (it does
// User::LoadLogicalDevice("ELOCD") and then loads every Z:\Sys\Bin\med*.pdd),
// but in this port EFILE's own threads are suppressed by the single-owner
// re-entry guard (genuine/efile/efile_glue.cpp), so nothing ever loads them.
// This file therefore installs the same two kernel objects the way the port
// installs its other logical devices (variant/usercon.cpp, variant/userfiles.cpp
// call Kern::InstallLogicalDevice the same way) and provides the media PDD the
// drop does not contain: every genuine media PDD here (medata/pccd_ata.cpp,
// medint/iram.cpp, medmmc) is bound to PC-Card, NAND or MMC hardware, none of
// which exists on this machine.
//
// What is genuine here and what is port glue:
//
//   * ELOCD LDD, TLocDrv/DMedia/DPrimaryMediaBase/TLocDrvRequest, the MBR and
//     partition-type handling, DLocalDrive channel semantics, drive numbering,
//     the "Media.*" PDD enumeration: ALL genuine, compiled from kernelhwsrv/.
//   * DPhysicalDevicePortAta / DPortMediaDriver: the port media PDD.  It is a
//     driver for the QEMU ATA/IDE controller, mirroring the shape of the
//     genuine medata/pccd_ata.cpp (ECaps/ERead/EWrite + an MBR scan in
//     PartitionInfo).  kernelhwsrv/ is never modified.
//   * the media HAL handler: the port's drive map, which a real phone takes
//     from its variant/board layer (UserHal::DriveInfo -> EHalGroupMedia).
//
// Regression rule: install nothing here that changes C:'s behaviour for the
// console shell.  The port's own FAT (variant/fat32.cpp) keeps serving the
// shell; this stack exists solely so the genuine file server can be handed a
// real local drive.

#include <drivers/locmedia.h>
#include <partitions.h>
#include <e32hal.h>
#include <kernel/kernel.h>
#include <kernel/kern_priv.h>
#include "qemu_variant.h"

extern "C" void* memclr(void* aTrg, unsigned aLength);

namespace {

// One local drive: LUN 0 of the first ATA/IDE disk QEMU exposes.  This is the
// same device the port's FAT mounts, so C: means the same volume in both
// stacks.
const TInt KPortLocalDrive0 = 0;
const TInt KPortMediaId0 = 0;
const TInt KPortSectorSize = 512;
const TInt KPortMaxSectorsPerRequest = 64;

// User-side TDriveInfoV18 (UserHal::DriveInfo).  EUSER is built with _UNICODE,
// so the drive/socket name fields are TBuf8<KMaxInfoName> (24 bytes each:
// measured against the genuine headers), not the TBuf<KMaxInfoName> the
// __KERNEL_MODE__ compilation would give us.  The HAL handler must write the
// *user* layout, so the record is spelled out here by offset.
struct TPortDriveInfoV18
    {
    TInt  iTotalSupportedDrives;
    TUint8 iDriveName[KMaxLocalDrives][24];
    TInt  iTotalSockets;
    TUint8 iSocketName[KMaxPBusSockets][24];
    TInt  iRuggedFileSystem;
    TUint iRegisteredDriveBitmask;
    };

void PercentDone() {}

// The local drive must sit on the same physical medium the port's FAT mounts,
// and that medium depends on the machine: QEMU q35 exposes the boot disk on an
// AHCI port (Fat device 4..7), older/IDE setups as Ata device 0..3.  Probe for
// the first present device that carries an MBR with a FAT partition, exactly
// the test variant/fat32.cpp FatMountInner applies.
const TUint8 KPortFatTypes[] =
    { 0x01, 0x04, 0x06, 0x0B, 0x0C, 0x0E, 0x1B, 0x1C, 0x1E };

TInt PortDiskProbe()
    {
    TUint8 mbr[512];
    AtaInit();
    for (TInt dev = 0; dev <= 8; ++dev)
        {
        if (!AtaPresent(dev))
            continue;
        if (AtaRead(dev, 0, 1, mbr) != KErrNone)
            continue;
        if (mbr[KPortSectorSize - 2] != 0x55 || mbr[KPortSectorSize - 1] != 0xAA)
            continue;
        for (TInt i = 0; i < KMBRMaxPrimaryPartitions; ++i)
            {
            TUint8 type = mbr[KMBRFirstPartitionOffset + i * 16 + 4];
            if (!type)
                continue;
            for (TUint k = 0; k < sizeof(KPortFatTypes); ++k)
                if (type == KPortFatTypes[k])
                    return dev;
            }
        }
    return -1;
    }

TInt gPortDiskDev = -1;

TInt PortDiskRead(TUint32 aLba, TUint aCount, TUint8* aBuf)
    { return AtaRead(gPortDiskDev, aLba, aCount, aBuf); }

TInt PortDiskWrite(TUint32 aLba, TUint aCount, const TUint8* aBuf)
    { return AtaWrite(gPortDiskDev, aLba, aCount, aBuf); }

TUint32 PortDiskSectors()
    { return AtaSectors(gPortDiskDev); }

}  // namespace

// ---------------------------------------------------------------------------
// Media HAL: EHalGroupMedia / EMediaHalDriveInfo
//
// Genuine ESTART's TFSStartup::Init (fileserver/estart/estart.cpp:2127) asks
// UserHal::DriveInfo() for the drive map and panics ESTART_7 with the error if
// it fails; without it LocalDriveInit() never runs and no drive is ever mapped.
// The port had no handler for this group at all, so every boot took
// ESTART_7 = KErrNotSupported.
// ---------------------------------------------------------------------------
static TInt PortMediaHalFunction(TAny*, TInt aFunction, TAny* a1, TAny*)
    {
    if (aFunction != EMediaHalDriveInfo)
        return KErrNotSupported;
    TPortDriveInfoV18 info;
    memclr(&info, sizeof(info));
    info.iTotalSupportedDrives = 1;
    info.iRuggedFileSystem = EFalse;
    info.iRegisteredDriveBitmask = 1u << KPortLocalDrive0;
    Kern::InfoCopy(*(TDes8*)a1, TPtrC8((const TUint8*)&info, sizeof(info)));
    return KErrNone;
    }

// The LDD factory with one probe: a channel create is exactly RLocalDrive /
// TBusLocalDrive::Connect arriving from the file server or from estart, so this
// line answers "did anyone actually open the drive" from the serial log.
// The genuine LDD channel, instrumented at its control entry.  One line per
// local-drive control a client issues - EControlRead=0, EControlWrite=1,
// EControlCaps=2 (d32locd.h TControl) - with its result, so a failure between
// a file system's mount and the media is attributable to one layer: this line
// is the LDD, DPortPrimaryMedia::Request is the media.  The genuine
// DLocalDrive::Request runs unchanged.
class DPortLocalDrive : public DLocalDrive
    {
public:
    virtual TInt Request(TInt aFunction, TAny* a1, TAny* a2)
        {
        TInt r = DLocalDrive::Request(aFunction, a1, a2);
        Kern::Printf("ELOCDPORT: LocDrv control fn=%d r=%d", aFunction, r);
        return r;
        }
    };

class DPortLocDrvFactory : public DLocalDriveFactory
    {
public:
    virtual TInt Create(DLogicalChannelBase*& aChannel)
        {
        aChannel = new DPortLocalDrive;
        TInt r = aChannel ? KErrNone : KErrNoMemory;
        Kern::Printf("ELOCDPORT: LocDrv channel create r=%d", r);
        return r;
        }
    };

// ---------------------------------------------------------------------------
// Primary media for the port drive.  Pure instrumentation around the genuine
// DPrimaryMediaBase state machine: it makes "did the drive actually open, and
// which requests reached the LDD" visible on the serial line, which is the
// only way to tell a local-drive failure from a file-system failure.
// ---------------------------------------------------------------------------
class DPortPrimaryMedia : public DPrimaryMediaBase
    {
public:
    virtual TInt Create(TMediaDevice aDevice, TInt aMediaId, TInt aLastMediaId);
    virtual TInt Connect(DLocalDrive* aLocalDrive);
    virtual TInt Request(TLocDrvRequest& aRequest);
    virtual TInt QuickCheckStatus();
    };

TInt DPortPrimaryMedia::Create(TMediaDevice aDevice, TInt aMediaId, TInt aLastMediaId)
    {
    TInt r = DPrimaryMediaBase::Create(aDevice, aMediaId, aLastMediaId);
    Kern::Printf("ELOCDPORT: primary media %d Create dev=%d r=%d",
                 aMediaId, (TInt)aDevice, r);
    return r;
    }

TInt DPortPrimaryMedia::Connect(DLocalDrive* aLocalDrive)
    {
    TInt r = DPrimaryMediaBase::Connect(aLocalDrive);
    Kern::Printf("ELOCDPORT: drive connect r=%d", r);
    return r;
    }

TInt DPortPrimaryMedia::QuickCheckStatus()
    {
    TInt r = DPrimaryMediaBase::QuickCheckStatus();
    if (r != KErrNone)
        Kern::Printf("ELOCDPORT: QuickCheckStatus r=%d", r);
    return r;
    }

TInt DPortPrimaryMedia::Request(TLocDrvRequest& aRequest)
    {
    Kern::Printf("ELOCDPORT: request id=%d pos=%d len=%d",
                 aRequest.Id(), (TInt)aRequest.Pos(), aRequest.Length());
    return DPrimaryMediaBase::Request(aRequest);
    }

// ---------------------------------------------------------------------------
// Port media PDD ("Media.Ata") over variant/qemu_ata.cpp.
// ---------------------------------------------------------------------------
// ---------------------------------------------------------------------------
// Data transfer for a request dispatched on the requesting thread.
//
// TLocDrvRequest::ReadRemote/WriteRemote target a *remote* thread: they fall
// back to TMessageBase::Client() when RemoteThread() is null.  This media is
// dispatched inline (see the note in DPortMediaDriver::Caps), so the message is
// the caller's own kernel message with neither a remote thread nor a client
// set, and those helpers answer KErrBadDescriptor.  The descriptor header was
// already validated by DPrimaryMediaBase::Request (Kern::ThreadGetDesInfo on
// the caller's address space), and the request runs on that very thread, so
// the transfer is a plain copy into/out of the descriptor.  Length clamping
// matches Kern::ThreadDesWrite.
static TInt PortRequestDesWrite(TLocDrvRequest& aRequest, const TDesC8& aSrc,
                                TInt anOffset)
    {
    if (aRequest.RemoteThread())
        return aRequest.WriteRemote(&aSrc, anOffset);
    TDes8* des = (TDes8*)aRequest.RemoteDes();
    if (!des)
        return KErrBadDescriptor;
    const TInt maxLen = des->MaxLength();
    TInt off = anOffset + aRequest.RemoteDesOffset();
    if (off < 0 || off > maxLen)
        return KErrBadDescriptor;
    TInt n = aSrc.Length();
    if (n > maxLen - off)
        n = maxLen - off;
    memcpy((TUint8*)des->Ptr() + off, aSrc.Ptr(), n);
    des->SetLength(off + n);
    return KErrNone;
    }

static TInt PortRequestDesRead(TLocDrvRequest& aRequest, TDes8& aDes,
                               TInt anOffset)
    {
    if (aRequest.RemoteThread())
        return aRequest.ReadRemote(&aDes, anOffset);
    TDes8* src = (TDes8*)aRequest.RemoteDes();
    if (!src)
        return KErrBadDescriptor;
    const TInt srcLen = src->Length();
    TInt off = anOffset + aRequest.RemoteDesOffset();
    if (off < 0 || off > srcLen)
        return KErrBadDescriptor;
    TInt n = aDes.MaxLength();
    if (n > srcLen - off)
        n = srcLen - off;
    memcpy((TUint8*)aDes.Ptr(), (TUint8*)src->Ptr() + off, n);
    aDes.SetLength(n);
    return KErrNone;
    }

class DPortMediaDriver : public DMediaDriver
    {
public:
    DPortMediaDriver(TInt aMediaId);
    virtual TInt Request(TLocDrvRequest& aRequest);
    virtual TInt PartitionInfo(TPartitionInfo& anInfo);
    virtual void NotifyPowerDown();
    virtual void NotifyEmergencyPowerDown();
    virtual void Disconnect(DLocalDrive* aLocalDrive, TThreadMessage* aMsg);
private:
    TInt Caps(TLocalDriveCapsV6& aInfo);
    TInt ReadSectors(TLocDrvRequest& aRequest);
    TInt WriteSectors(TLocDrvRequest& aRequest);
    TUint32 iHiddenSectors;
    TUint32 iSectors;
    TUint32 iLba;               // first sector of the partition the drive maps
    TLocDrvRequest* iCurrentReq;
    TUint8 iSectorBuf[KPortSectorSize] __attribute__((aligned(8)));
    };

DPortMediaDriver::DPortMediaDriver(TInt aMediaId)
    : DMediaDriver(aMediaId), iHiddenSectors(0), iSectors(0), iLba(0),
      iCurrentReq(0)
    {
    iTotalSizeInBytes = 0;
    }

TInt DPortMediaDriver::Caps(TLocalDriveCapsV6& aInfo)
    {
    aInfo.iType = EMediaHardDisk;
    aInfo.iConnectionBusType = EConnectionBusInternal;
    aInfo.iDriveAtt = KDriveAttLocal;
    aInfo.iMediaAtt = KMediaAttFormattable;
    aInfo.iFileSystemId = KDriveFileSysFAT;
    aInfo.iHiddenSectors = iHiddenSectors;
    aInfo.iBlockSize = KPortSectorSize;
    SetTotalSizeInBytes(aInfo);
    // The genuine medata PDD returns KErrCompletion here (pccd_ata.cpp:1789)
    // because its requests reach the driver through the media DFC thread,
    // which translates "completed synchronously" for the client.  This media
    // is dispatched on the caller's thread instead - DPrimaryMediaBase::Request
    // takes the no-DFC-queue path ("must be a fixed media device ... pass
    // request straight through", locmedia.cpp:2130-2136) - so the driver's
    // return value IS the client's result and KErrCompletion would surface as
    // an error.  Report the real result.
    return KErrNone;
    }

TInt DPortMediaDriver::ReadSectors(TLocDrvRequest& aRequest)
    {
    TInt64 pos = aRequest.Pos();
    TInt len = aRequest.Length();
    if (pos < 0 || len < 0)
        return KErrArgument;
    // Honour the sub-sector start offset: F32 reads 4-byte FAT entries at
    // unaligned positions, so the bytes before pos%512 in the first sector are
    // not part of the request and must be skipped, not returned (the genuine
    // driver computes the same offset, pccd_ata.cpp:1431 sectorBufOffset).
    TInt skip = (TInt)(pos % KPortSectorSize);
    TUint32 lba = (TUint32)(pos / KPortSectorSize);
    TInt bytesLeft = len;
    TInt r = KErrNone;
    while (bytesLeft > 0)
        {
        r = PortDiskRead(lba, 1, iSectorBuf);
        if (r != KErrNone)
            break;
        TInt avail = KPortSectorSize - skip;
        TInt n = bytesLeft < avail ? bytesLeft : avail;
        TPtrC8 src(iSectorBuf + skip, n);
        r = PortRequestDesWrite(aRequest, src, len - bytesLeft);
        if (r != KErrNone)
            break;
        bytesLeft -= n;
        skip = 0;
        ++lba;
        }
    return r;
    }

TInt DPortMediaDriver::WriteSectors(TLocDrvRequest& aRequest)
    {
    TInt64 pos = aRequest.Pos();
    TInt len = aRequest.Length();
    if (pos < 0 || len < 0)
        return KErrArgument;
    // Unaligned writes do read-modify-write of the partial first/last sectors
    // so neighbouring bytes survive (same offset computation as the genuine
    // driver, pccd_ata.cpp:1431 sectorBufOffset).
    TInt skip = (TInt)(pos % KPortSectorSize);
    TUint32 lba = (TUint32)(pos / KPortSectorSize);
    TInt bytesLeft = len;
    TInt r = KErrNone;
    while (bytesLeft > 0)
        {
        TInt avail = KPortSectorSize - skip;
        TInt n = bytesLeft < avail ? bytesLeft : avail;
        TBool partial = (skip != 0) || (n < KPortSectorSize);
        if (partial)
            {
            r = PortDiskRead(lba, 1, iSectorBuf);
            if (r != KErrNone)
                break;
            }
        TPtr8 dst(iSectorBuf + skip, n, n);
        r = PortRequestDesRead(aRequest, dst, len - bytesLeft);
        if (r != KErrNone)
            break;
        r = PortDiskWrite(lba, 1, iSectorBuf);
        if (r != KErrNone)
            break;
        bytesLeft -= n;
        skip = 0;
        ++lba;
        }
    return r;
    }

TInt DPortMediaDriver::Request(TLocDrvRequest& aRequest)
    {
    TInt id = aRequest.Id();
    if (id == DLocalDrive::ECaps)
        {
        TLocalDriveCapsV6& c = *(TLocalDriveCapsV6*)aRequest.RemoteDes();
        TInt r = Caps(c);
        c.iSize = aRequest.Drive()->iPartitionLen;
        c.iPartitionType = aRequest.Drive()->iPartitionType;
        Kern::Printf("ELOCDPORT: media caps r=%d type=%d att=%x size=%x",
                     r, (TInt)c.iType, (TUint)c.iDriveAtt,
                     (TUint)I64LOW(c.iSize));
        return r;
        }
    TInt r;
    iCurrentReq = &aRequest;
    switch (id)
        {
        case DLocalDrive::ERead:
            r = ReadSectors(aRequest);
            break;
        case DLocalDrive::EWrite:
            r = WriteSectors(aRequest);
            break;
        default:
            iCurrentReq = 0;
            return KErrNotSupported;
        }
    iCurrentReq = 0;
    // Failures only: a successful read is already visible as
    // "LocDrv control fn=0 r=0", and one line per sector would flood the log.
    if (r != KErrNone)
        Kern::Printf("ELOCDPORT: media r/w id=%d FAILED r=%d", id, r);
    // No TLocDrvRequest::Complete() here: this media is dispatched on the
    // requesting thread, not through a media DFC thread (see the note in Caps,
    // and DPrimaryMediaBase::Request's no-DFC-queue path), so the driver's
    // return value is the request result and Complete() would target the
    // caller's own kernel message.  ReadSectors/WriteSectors have already
    // copied the data through WriteRemote/ReadRemote.
    return r;
    }

TInt DPortMediaDriver::PartitionInfo(TPartitionInfo& anInfo)
    {
    anInfo.iPartitionCount = 0;
    if (iSectors == 0)
        iSectors = PortDiskSectors();
    if (iSectors == 0)
        {
        PartitionInfoComplete(KErrNotReady);
        return KErrNotReady;
        }
    TInt r = PortDiskRead(0, 1, iSectorBuf);
    if (r != KErrNone)
        {
        PartitionInfoComplete(r);
        return r;
        }
    if (*(TUint16*)(&iSectorBuf[KMBRSignatureOffset]) != KMBRSignature)
        {
        // Not an MBR: whole-media FAT (superfloppy). One partition covering
        // the device, which is what the FAT FSY expects in that case.
        TPartitionEntry* e = anInfo.iEntry;
        e->iPartitionBaseAddr = 0;
        e->iPartitionLen = (TInt64)iSectors << 9;
        e->iBootIndicator = 0;
        e->iPartitionType = KPartitionTypeWin95FAT32LBA;
        anInfo.iPartitionCount = 1;
        anInfo.iMediaSizeInBytes = (Int64)iSectors << 9;
        PartitionInfoComplete(KErrNone);
        return KErrNone;
        }

    // Genuine MBR scan, same ordering as medata/pccd_ata.cpp:1753-1773: the
    // x86 default boot partition first, then the remaining FAT/FAT32 ones.
    TMBRPartitionEntry* pe =
        (TMBRPartitionEntry*)(&iSectorBuf[KMBRFirstPartitionOffset]);
    TInt count = 0;
    TInt defaultPartition = -1;
    for (TInt i = 0; i < KMBRMaxPrimaryPartitions; ++i, ++pe)
        {
        if (pe->IsDefaultBootPartition())
            {
            TPartitionEntry* e = anInfo.iEntry;
            e->iPartitionBaseAddr = (TInt64)pe->iFirstSector << 9;
            e->iPartitionLen = (TInt64)pe->iNumSectors << 9;
            e->iBootIndicator = pe->iX86BootIndicator;
            e->iPartitionType = pe->iPartitionType;
            iHiddenSectors = pe->iFirstSector;
            iLba = pe->iFirstSector;
            defaultPartition = i;
            ++count;
            break;
            }
        }
    pe = (TMBRPartitionEntry*)(&iSectorBuf[KMBRFirstPartitionOffset]);
    for (TInt i = 0; i < KMBRMaxPrimaryPartitions; ++i, ++pe)
        {
        if (i == defaultPartition)
            continue;
        if (!(pe->IsValidDosPartition() || pe->IsValidFAT32Partition()))
            continue;
        TPartitionEntry* e = anInfo.iEntry + count;
        e->iPartitionBaseAddr = (TInt64)pe->iFirstSector << 9;
        e->iPartitionLen = (TInt64)pe->iNumSectors << 9;
        e->iBootIndicator = pe->iX86BootIndicator;
        e->iPartitionType = pe->iPartitionType;
        if (defaultPartition < 0)
            {
            iHiddenSectors = pe->iFirstSector;
            iLba = pe->iFirstSector;
            }
        ++count;
        }
    anInfo.iPartitionCount = count;
    anInfo.iMediaSizeInBytes = (Int64)iSectors << 9;
    PartitionInfoComplete(KErrNone);
    return KErrNone;
    }

void DPortMediaDriver::NotifyPowerDown()
    {
    if (iCurrentReq)
        Complete(*iCurrentReq, KErrNotReady);
    iCurrentReq = 0;
    }

void DPortMediaDriver::NotifyEmergencyPowerDown()
    {
    if (iCurrentReq)
        Complete(*iCurrentReq, KErrNotReady);
    iCurrentReq = 0;
    }

void DPortMediaDriver::Disconnect(DLocalDrive* /*aLocalDrive*/, TThreadMessage* /*aMsg*/)
    {
    }

class DPhysicalDevicePortAta : public DPhysicalDevice
    {
public:
    DPhysicalDevicePortAta();
    virtual TInt Install();
    virtual void GetCaps(TDes8& aDes) const;
    virtual TInt Create(DBase*& aChannel, TInt aMediaId, const TDesC8* anInfo,
                        const TVersion& aVer);
    virtual TInt Validate(TInt aDeviceType, const TDesC8* anInfo, const TVersion& aVer);
    virtual TInt Info(TInt aFunction, TAny* a1);
    };

DPhysicalDevicePortAta::DPhysicalDevicePortAta()
    {
    iUnitsMask = 0x1;
    iVersion = TVersion(KMediaDriverInterfaceMajorVersion,
                        KMediaDriverInterfaceMinorVersion,
                        KMediaDriverInterfaceBuildVersion);
    }

TInt DPhysicalDevicePortAta::Install()
    {
    // Name pattern the LDD enumerates: _LIT(KLitMediaDriverName, "Media.*").
    _LIT(KPddName, "Media.Ata");
    return SetName(&KPddName);
    }

void DPhysicalDevicePortAta::GetCaps(TDes8&) const
    {
    }

TInt DPhysicalDevicePortAta::Create(DBase*& aChannel, TInt aMediaId,
                                    const TDesC8*, const TVersion& aVer)
    {
    if (!Kern::QueryVersionSupported(iVersion, aVer))
        return KErrNotSupported;
    DPortMediaDriver* pD = new DPortMediaDriver(aMediaId);
    aChannel = pD;
    TInt r = KErrNoMemory;
    if (pD)
        {
        r = KErrNone;
        if (PortDiskSectors() == 0)
            r = KErrNotReady;
        }
    if (r == KErrNone)
        pD->OpenMediaDriverComplete(KErrNone);
    return r;
    }

TInt DPhysicalDevicePortAta::Validate(TInt aDeviceType, const TDesC8*,
                                      const TVersion& aVer)
    {
    if (!Kern::QueryVersionSupported(iVersion, aVer))
        return KErrNotSupported;
    if (!__IS_FIXED(aDeviceType))
        return KErrNotSupported;
    return KErrNone;
    }

TInt DPhysicalDevicePortAta::Info(TInt aFunction, TAny*)
    {
    if (aFunction == EPriority)
        return KMediaDriverPriorityNormal;
    return KErrNotSupported;
    }

// ---------------------------------------------------------------------------
// Installation. Called once from GenuineBootLaunch, before any genuine
// user-side process is started.
// ---------------------------------------------------------------------------
void PortLocalDriveInit()
    {
    NKern::ThreadEnterCS();

    TInt hr = Kern::AddHalEntry(EHalGroupMedia, PortMediaHalFunction, 0);
    Kern::Printf("ELOCDPORT: media HAL (EHalGroupMedia/DriveInfo) r=%d", hr);

    // LDD: the genuine ELOCD factory, installed under its genuine name "LocDrv".
    DPortLocDrvFactory* ldd = new DPortLocDrvFactory;
    TInt lr = KErrNoMemory;
    if (ldd)
        lr = Kern::InstallLogicalDevice(ldd);
    Kern::Printf("ELOCDPORT: LocDrv LDD install r=%d", lr);

    // PDD: registered in the kernel's physical-device container so the LDD's
    // own "Media.*" enumeration (RPhysicalDeviceArray::GetDriverList) finds it.
    DPhysicalDevicePortAta* pdd = new DPhysicalDevicePortAta;
    TInt pr = KErrNoMemory;
    if (pdd)
        pr = Kern::InstallPhysicalDevice(pdd);
    Kern::Printf("ELOCDPORT: Media.Ata PDD install r=%d", pr);

    gPortDiskDev = PortDiskProbe();
    Kern::Printf("ELOCDPORT: local disk device=%d sectors=%u", gPortDiskDev,
                 gPortDiskDev < 0 ? 0u : PortDiskSectors());
    if (lr == KErrNone && pr == KErrNone && gPortDiskDev >= 0)
        {
        // One fixed media device, one local drive (KDriveC / local drive 0).
        // RegisterMediaDevice creates the DMedia objects and, on the first
        // drive open, ELOCD opens the PDD it finds through "Media.*".
        DPortPrimaryMedia* pm = new DPortPrimaryMedia;
        TInt rr = KErrNoMemory;
        if (pm)
            {
            static const TInt drives[1] = { KPortLocalDrive0 };
            _LIT(KMediaName, "QemuAta");
            rr = LocDrv::RegisterMediaDevice(EFixedMedia2, 1, drives, pm, 1,
                                             KMediaName);
            // No DMedia::Close() on failure: the genuine LDD declares it but
            // this source set does not define it (it is only reachable through
            // the LDD's own teardown path), and a failed registration is
            // already fatal for this stack.
            }
        Kern::Printf("ELOCDPORT: RegisterMediaDevice(EFixedMedia2, drive %d) r=%d",
                     KPortLocalDrive0, rr);
        }
    else
        {
        Kern::Printf("ELOCDPORT: media device not registered "
                     "(ldd=%d pdd=%d disk=%d)", lr, pr, gPortDiskDev);
        }

    NKern::ThreadLeaveCS();
    }
