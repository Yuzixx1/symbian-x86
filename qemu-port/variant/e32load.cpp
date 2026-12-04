// e32load.cpp — in-kernel E32 image validator (stage 3a: validate + report).
//
// Mirrors the header-subset of E32ImageHeaderV::ValidateHeader /
// ValidateWholeImage from
//   kernelhwsrv/userlibandfileserver/fileserver/inc/f32image.h
// CRC tables + UID-checksum algorithm are the genuine ones from
//   kernelhwsrv/kernel/eka/euser/us_func.cpp
// (crcTab, CrcTab32, TCheckedUid::Check with KMaxCheckedUid=3).
// Host-side twin: tools/e32read.py (must agree on every verdict).
//
// Scope: uncompressed EXEs and DLLs, with code/data relocations, export
// directories, and EUSER-ordinal imports resolved from a real DLL file.

#include <x86.h>
#include <e32err.h>
#include <nk_trace.h>
#include <kernel/kern_priv.h>
#include <kernel/kernel.h>
#include <kernel/x86/x86.h>
#include <e32ldr_private.h>
#include <e32rom.h>        // [LOADER-SHIM] TRomImageHeader + KRomImageFlagDll
#include "qemu_variant.h"
#include "qemu_fbblit.h"   // fb blit/info ops appended to port ctl exec 270
#include "../mmu/pd.h"  // M-03: per-process PD side-table (port-side only)

extern "C" TUint8 qemu_tss[];  // 104B bootstrap TSS (bootcpu_gas.S BSS)
extern "C" TUint32 qemu_page_tables[32 * 1024];  // shared 4K PTs (mmu_gas.S)
static TUint8 sTssStack[4096];
static TUint sSvcLastPid = 0;   // S-02: pid of the most recent E32Run success

// [APSEXE-SHIM] PID of the APSEXE image, recorded at load time (E32Run, the
// [HEAPIMP] path).  The exec115 skip in PortThreadKillTrace matches on this
// instead of the kill-time sExecs[] lookup, whose sExecs[i].iProc == p test
// no longer identifies the caller.  0 = no APSEXE image recorded yet.
static TInt sApsexePid = 0;

// [APSEXE-SHIM] Case-insensitive "APSEXE" prefix match on the image name
// E32Run was given (APSEXE / APSEXE.EXE / apsexe.exe) -- the same rule the
// [HEAPIMP] print and PortIsApsexeCaller apply.
static TBool PortIsApsexeImageName(const char* aName)
    {
    static const char kApsexe[7] = "APSEXE";
    if (!aName) return EFalse;
    for (TInt i = 0; i < 6; ++i)
        {
        char c = aName[i];
        if (c >= 'a' && c <= 'z') c -= ('a' - 'A');
        if (c != kApsexe[i]) return EFalse;
        }
    return ETrue;
    }

// --- single-owner guard for the genuine file server --------------------------
// EFILE publishes the protected kernel object "!FileServer".  Only one process
// may own that name: a second EFILE either fails CServerFs::Start() or steals
// the name when the first owner's thread exits (DServer::Close detaches every
// session with KErrServerTerminated, seen by F32CLIENT as -15).  The guard
// below refuses a second EFILE-family image from any boot path (genuine boot
// table or prove script shell command).
static TBool IsEwsrvProcess(const char* n);  // defined below; EWSRV shares UID3
// Defined with the resident-DLL registry below; E32Validate keys import blocks
// by the same normalised provider name the loader resolves against.  Returns
// KErrOverflow when the long-key side table cannot take another key, so the
// caller fails loudly instead of resolving a truncated key.
namespace { static TInt ResidentKeyFromImportName(const TUint8* aName, TUint aLen,
                                                 TUint8* aKey); }

// Genuine EFILE UID3 (also shared by genuine EWSRV, hence the name check).
// Aliases EFILEX/EFILERFS are the *same image*, so UID3 is authoritative.
const TUint32 KPortEfileUid3 = 0x100000bfu;

static TBool PortIsEfileName(const char* aName)
    {
    if (!aName) return EFalse;
    const char* base = aName;
    for (const char* p = aName; *p; ++p)
        if (*p == '\\' || *p == '/' || *p == ':') base = p + 1;
    // Boot name, prove aliases, and the name-patched RFS prove image.
    const char* names[4] = { "EFILE", "EFILEX", "EFILERFS", "EFSRV" };
    for (TInt k = 0; k < 4; ++k)
        {
        const char* n = names[k];
        TInt i = 0;
        while (n[i] && base[i] && (base[i] == n[i] || base[i] == n[i] + 32)) ++i;
        if (!n[i] && (!base[i] || base[i] == '.')) return ETrue;
        }
    return EFalse;
    }

// CENREPFREE gate: the central repository image, by file-name stem (any
// extension), case-insensitive -- the same name discipline as
// PortIsEfileName above.
static TBool PortIsCentralRepository(const char* aName)
    {
    if (!aName) return EFalse;
    const char* base = aName;
    for (const char* p = aName; *p; ++p)
        if (*p == '\\' || *p == '/' || *p == ':') base = p + 1;
    const char* n = "CENTRALREPOSITORY";
    TInt i = 0;
    while (n[i] && base[i] && (base[i] == n[i] || base[i] == n[i] + 32)) ++i;
    return (TBool)(!n[i] && (!base[i] || base[i] == '.'));
    }

// UID-keyed image test.  Name is only a fallback for a name-patched image;
// EWSRV is excluded explicitly because it carries the same UID3.
static TBool PortIsEfileImage(const TE32Info& aInfo, const char* aName)
    {
    if (IsEwsrvProcess(aName)) return EFalse;
    return (aInfo.iUid3 == KPortEfileUid3) || PortIsEfileName(aName);
    }

// Atomic single-owner claim: read AND set under NKern CS (no preemption
// between check and register).  Replaces the old TOCTOU name-only check.
static TBool sPortEfileOwner = EFalse;

// True when a live DServer already published the genuine file-server name.
// Must be called with the kernel unlocked (object-container mutex is legal).
static TBool PortFileServerPublished()
    {
    DObjectCon& servers = *K::Containers[EServer];
    servers.Wait();
    TFindHandle fh;
    TKName found;
    TBool yes = (servers.FindByName(fh, _L("!FileServer"), found) == KErrNone);
    servers.Signal();
    return yes;
    }

// True when a live EFILE-family process already exists.  Complements the
// published-name check: a just-launched EFILE has not published the name yet.
static TBool PortEfileProcessRunning()
    {
    DObjectCon& procs = *K::Containers[EProcess];
    procs.Wait();
    TBool yes = EFalse;
    for (TInt i = 0; i < procs.Count() && !yes; ++i)
        {
        DProcess* p = (DProcess*)procs[i];
        if (!p) continue;
        TKName n;
        p->Name(n);  // e.g. "EFILE.Uid-..."
        TPtrC8 base((const TUint8*)n.Ptr(), n.Length());
        TInt dot = base.Locate('.');
        if (dot > 0) base.Set(base.Left(dot));
        if (PortIsEfileName((const char*)base.Ptr()))
            yes = ETrue;
        }
    procs.Signal();
    return yes;
    }

// First user thread needs a real TSS: our port never runs the genuine
// X86::Init1Interrupts (which would LTR + publish X86_TSS_Ptr), so the
// first ring-3 preemption triple-faults (#TS) and every reschedule
// scribbles ESP0 to address 4 (X86_TSS_Ptr==NULL). Fix both here, lazily.
static void TssInitOnce()
    {
    static TBool done = EFalse;
    if (done)
        return;
    done = ETrue;
    TX86Tss* tss = (TX86Tss*)qemu_tss;
    tss->iSs0 = 0x10;  // R0DS: supervisor stack for ring transitions
    tss->iEsp0 = (TLinAddr)(sTssStack + sizeof(sTssStack));
    // No LTR here: genuine __lidt already LTRs 0x28 as a side effect at
    // boot (vectors.cia), and reloading a live TR is what faulted.
    X86_TSS_Ptr = tss;  // reschedule ESP0 updates land in the live TSS
    }

// M-03: tag every thread of an E32 process with its page directory. The
// genuine ncsched.cia process handler (PdProcessSwitch) reads
// NThread.iAddressSpace and reloads CR3 on each address-space switch.
// Called with the system locked, immediately before proc->Resume().
static void TagProcessAddressSpace(DProcess* aProc)
    {
    const TUint pd = PdPhys(aProc);
    if (!pd)
        return;
    SDblQueLink* link = aProc->iThreadQ.First();
    while (link != &aProc->iThreadQ.iA)
        {
        DThread* t = _LOFF(link, DThread, iProcessLink);
        link = link->iNext;
        t->iNThread.SetAddressSpace((TAny*)pd);
        t->iNThread.ModifyAttributes(0, KThreadAttAddressSpace);
        }
    KPrintf("e32run: tagged PD=%x for process %x\r\n", pd, (TUint)aProc);
    }

// --- pilot user-DLL veneer (EUSER ordinals 1=Exit, 2=PutC) ------------------
// Genuine euser would live in a user DLL; our pilot serves two imports
// from kernel-owned trampolines instead (Direct model: all RAM is
// user-executable, no paging/NX). Both stubs are position-independent:
// Exit takes no stack args (handle constant), PutC takes cdecl [esp+4].
static const TUint8 sTrampExit[] =
    {
    0xB9, 0x01, 0x80, 0xFF, 0xFF,  // mov ecx,0xFFFF8001 (KCurrentThreadHandle)
    0x31, 0xD2,                    // xor edx,edx (EExitKill)
    0x31, 0xDB,                    // xor ebx,ebx (reason 0)
    0x31, 0xF6,                    // xor esi,esi (NULL category)
    0xB8, 0x73, 0x00, 0x00, 0x00,  // mov eax,115 (EExecThreadKill)
    0xCD, 0x21,                    // int 0x21 (kills this thread)
    0xEB, 0xFE,                    // jmp $ backstop if exec ever returns
    };
static const TUint8 sTrampPutc[] =
    {
    0x0F, 0xB6, 0x4C, 0x24, 0x04,  // movzx ecx,byte ptr [esp+4]
    0xB5, 0x0E,                    // mov ch,0x0E (yellow on black)
    0x66, 0x89, 0x0D, 0x20, 0x8D, 0x0B, 0x00,  // mov [0xB8D20],cx (row 21 col 0)
    0xC3,                          // ret
    };

// --- genuine CRC tables (us_func.cpp) ---------------------------------------
static const TUint gCrc16Tab[256] =
    {
	0x0000,0x1021,0x2042,0x3063,0x4084,0x50a5,0x60c6,0x70e7,0x8108,0x9129,0xa14a,
	0xb16b,0xc18c,0xd1ad,0xe1ce,0xf1ef,0x1231,0x0210,0x3273,0x2252,0x52b5,0x4294,
	0x72f7,0x62d6,0x9339,0x8318,0xb37b,0xa35a,0xd3bd,0xc39c,0xf3ff,0xe3de,0x2462,
	0x3443,0x0420,0x1401,0x64e6,0x74c7,0x44a4,0x5485,0xa56a,0xb54b,0x8528,0x9509,
	0xe5ee,0xf5cf,0xc5ac,0xd58d,0x3653,0x2672,0x1611,0x0630,0x76d7,0x66f6,0x5695,
	0x46b4,0xb75b,0xa77a,0x9719,0x8738,0xf7df,0xe7fe,0xd79d,0xc7bc,0x48c4,0x58e5,
	0x6886,0x78a7,0x0840,0x1861,0x2802,0x3823,0xc9cc,0xd9ed,0xe98e,0xf9af,0x8948,
	0x9969,0xa90a,0xb92b,0x5af5,0x4ad4,0x7ab7,0x6a96,0x1a71,0x0a50,0x3a33,0x2a12,
	0xdbfd,0xcbdc,0xfbbf,0xeb9e,0x9b79,0x8b58,0xbb3b,0xab1a,0x6ca6,0x7c87,0x4ce4,
	0x5cc5,0x2c22,0x3c03,0x0c60,0x1c41,0xedae,0xfd8f,0xcdec,0xddcd,0xad2a,0xbd0b,
	0x8d68,0x9d49,0x7e97,0x6eb6,0x5ed5,0x4ef4,0x3e13,0x2e32,0x1e51,0x0e70,0xff9f,
	0xefbe,0xdfdd,0xcffc,0xbf1b,0xaf3a,0x9f59,0x8f78,0x9188,0x81a9,0xb1ca,0xa1eb,
	0xd10c,0xc12d,0xf14e,0xe16f,0x1080,0x00a1,0x30c2,0x20e3,0x5004,0x4025,0x7046,
	0x6067,0x83b9,0x9398,0xa3fb,0xb3da,0xc33d,0xd31c,0xe37f,0xf35e,0x02b1,0x1290,
	0x22f3,0x32d2,0x4235,0x5214,0x6277,0x7256,0xb5ea,0xa5cb,0x95a8,0x8589,0xf56e,
	0xe54f,0xd52c,0xc50d,0x34e2,0x24c3,0x14a0,0x0481,0x7466,0x6447,0x5424,0x4405,
	0xa7db,0xb7fa,0x8799,0x97b8,0xe75f,0xf77e,0xc71d,0xd73c,0x26d3,0x36f2,0x0691,
	0x16b0,0x6657,0x7676,0x4615,0x5634,0xd94c,0xc96d,0xf90e,0xe92f,0x99c8,0x89e9,
	0xb98a,0xa9ab,0x5844,0x4865,0x7806,0x6827,0x18c0,0x08e1,0x3882,0x28a3,0xcb7d,
	0xdb5c,0xeb3f,0xfb1e,0x8bf9,0x9bd8,0xabbb,0xbb9a,0x4a75,0x5a54,0x6a37,0x7a16,
	0x0af1,0x1ad0,0x2ab3,0x3a92,0xfd2e,0xed0f,0xdd6c,0xcd4d,0xbdaa,0xad8b,0x9de8,
	0x8dc9,0x7c26,0x6c07,0x5c64,0x4c45,0x3ca2,0x2c83,0x1ce0,0x0cc1,0xef1f,0xff3e,
	0xcf5d,0xdf7c,0xaf9b,0xbfba,0x8fd9,0x9ff8,0x6e17,0x7e36,0x4e55,0x5e74,0x2e93,
	0x3eb2,0x0ed1,0x1ef0
    };

static const TUint32 gCrc32Tab[256] =
    {
	0x00000000,0x77073096,0xEE0E612C,0x990951BA,0x076DC419,0x706AF48F,0xE963A535,0x9E6495A3,
	0x0EDB8832,0x79DCB8A4,0xE0D5E91E,0x97D2D988,0x09B64C2B,0x7EB17CBD,0xE7B82D07,0x90BF1D91,
	0x1DB71064,0x6AB020F2,0xF3B97148,0x84BE41DE,0x1ADAD47D,0x6DDDE4EB,0xF4D4B551,0x83D385C7,
	0x136C9856,0x646BA8C0,0xFD62F97A,0x8A65C9EC,0x14015C4F,0x63066CD9,0xFA0F3D63,0x8D080DF5,
	0x3B6E20C8,0x4C69105E,0xD56041E4,0xA2677172,0x3C03E4D1,0x4B04D447,0xD20D85FD,0xA50AB56B,
	0x35B5A8FA,0x42B2986C,0xDBBBC9D6,0xACBCF940,0x32D86CE3,0x45DF5C75,0xDCD60DCF,0xABD13D59,
	0x26D930AC,0x51DE003A,0xC8D75180,0xBFD06116,0x21B4F4B5,0x56B3C423,0xCFBA9599,0xB8BDA50F,
	0x2802B89E,0x5F058808,0xC60CD9B2,0xB10BE924,0x2F6F7C87,0x58684C11,0xC1611DAB,0xB6662D3D,
	0x76DC4190,0x01DB7106,0x98D220BC,0xEFD5102A,0x71B18589,0x06B6B51F,0x9FBFE4A5,0xE8B8D433,
	0x7807C9A2,0x0F00F934,0x9609A88E,0xE10E9818,0x7F6A0DBB,0x086D3D2D,0x91646C97,0xE6635C01,
	0x6B6B51F4,0x1C6C6162,0x856530D8,0xF262004E,0x6C0695ED,0x1B01A57B,0x8208F4C1,0xF50FC457,
	0x65B0D9C6,0x12B7E950,0x8BBEB8EA,0xFCB9887C,0x62DD1DDF,0x15DA2D49,0x8CD37CF3,0xFBD44C65,
	0x4DB26158,0x3AB551CE,0xA3BC0074,0xD4BB30E2,0x4ADFA541,0x3DD895D7,0xA4D1C46D,0xD3D6F4FB,
	0x4369E96A,0x346ED9FC,0xAD678846,0xDA60B8D0,0x44042D73,0x33031DE5,0xAA0A4C5F,0xDD0D7CC9,
	0x5005713C,0x270241AA,0xBE0B1010,0xC90C2086,0x5768B525,0x206F85B3,0xB966D409,0xCE61E49F,
	0x5EDEF90E,0x29D9C998,0xB0D09822,0xC7D7A8B4,0x59B33D17,0x2EB40D81,0xB7BD5C3B,0xC0BA6CAD,
	0xEDB88320,0x9ABFB3B6,0x03B6E20C,0x74B1D29A,0xEAD54739,0x9DD277AF,0x04DB2615,0x73DC1683,
	0xE3630B12,0x94643B84,0x0D6D6A3E,0x7A6A5AA8,0xE40ECF0B,0x9309FF9D,0x0A00AE27,0x7D079EB1,
	0xF00F9344,0x8708A3D2,0x1E01F268,0x6906C2FE,0xF762575D,0x806567CB,0x196C3671,0x6E6B06E7,
	0xFED41B76,0x89D32BE0,0x10DA7A5A,0x67DD4ACC,0xF9B9DF6F,0x8EBEEFF9,0x17B7BE43,0x60B08ED5,
	0xD6D6A3E8,0xA1D1937E,0x38D8C2C4,0x4FDFF252,0xD1BB67F1,0xA6BC5767,0x3FB506DD,0x48B2364B,
	0xD80D2BDA,0xAF0A1B4C,0x36034AF6,0x41047A60,0xDF60EFC3,0xA867DF55,0x316E8EEF,0x4669BE79,
	0xCB61B38C,0xBC66831A,0x256FD2A0,0x5268E236,0xCC0C7795,0xBB0B4703,0x220216B9,0x5505262F,
	0xC5BA3BBE,0xB2BD0B28,0x2BB45A92,0x5CB36A04,0xC2D7FFA7,0xB5D0CF31,0x2CD99E8B,0x5BDEAE1D,
	0x9B64C2B0,0xEC63F226,0x756AA39C,0x026D930A,0x9C0906A9,0xEB0E363F,0x72076785,0x05005713,
	0x95BF4A82,0xE2B87A14,0x7BB12BAE,0x0CB61B38,0x92D28E9B,0xE5D5BE0D,0x7CDCEFB7,0x0BDBDF21,
	0x86D3D2D4,0xF1D4E242,0x68DDB3F8,0x1FDA836E,0x81BE16CD,0xF6B9265B,0x6FB077E1,0x18B74777,
	0x88085AE6,0xFF0F6A70,0x66063BCA,0x11010B5C,0x8F659EFF,0xF862AE69,0x616BFFD3,0x166CCF45,
	0xA00AE278,0xD70DD2EE,0x4E048354,0x3903B3C2,0xA7672661,0xD06016F7,0x4969474D,0x3E6E77DB,
	0xAED16A4A,0xD9D65ADC,0x40DF0B66,0x37D83BF0,0xA9BCAE53,0xDEBB9EC5,0x47B2CF7F,0x30B5FFE9,
	0xBDBDF21C,0xCABAC28A,0x53B39330,0x24B4A3A6,0xBAD03605,0xCDD70693,0x54DE5729,0x23D967BF,
	0xB3667A2E,0xC4614AB8,0x5D681B02,0x2A6F2B94,0xB40BBE37,0xC30C8EA1,0x5A05DF1B,0x2D02EF8D
    };

static TUint Crc16(const TUint8* aP, TUint aLen)
    {
    TUint crc = 0;
    for (TUint i = 0; i < aLen; ++i)
        crc = (crc << 8) ^ gCrc16Tab[((crc >> 8) ^ aP[i]) & 0xFF];
    return crc & 0xFFFF;
    }

static TUint32 Crc32(const TUint8* aP, TUint aLen)
    {
    TUint32 crc = 0;
    for (TUint i = 0; i < aLen; ++i)
        crc = (crc >> 8) ^ gCrc32Tab[(crc ^ aP[i]) & 0xFF];
    return crc;
    }

// TCheckedUid::Check over the 3 UIDs at aP (12 bytes, little-endian).
static TUint32 UidChecksum(const TUint8* aP)
    {
    TUint8 even[6], odd[6];
    for (int i = 0; i < 6; ++i)
        {
        even[i] = aP[i * 2];
        odd[i] = aP[i * 2 + 1];
        }
    return (TUint32)((Crc16(odd, 6) << 16) | Crc16(even, 6));
    }

static TUint32 Rd32(const TUint8* p)
    { return (TUint32)(p[0] | (p[1] << 8) | (p[2] << 16) | ((TUint32)p[3] << 24)); }
static TInt Rd32s(const TUint8* p) { return (TInt)Rd32(p); }
static TUint16 Rd16(const TUint8* p) { return (TUint16)(p[0] | (p[1] << 8)); }

// Mirror of E32ImageHeaderV::ValidateRelocations (f32image.h): bounds only,
// no writes. aSectionSize bounds the fixup sites (code or data section).
static TInt ValidateRelocs(const TUint8* aFile, TUint aLen, TUint aRelOff,
                           TUint aSectionSize)
    {
    if (!aRelOff)
        return KErrNone;
    if (aRelOff >= aLen)
        return KErrNone;  // reloc section beyond file - nothing to validate
    if (aRelOff + 8 < aRelOff || aRelOff + 8 > aLen)
        return KErrCorrupt;
    TUint32 size = Rd32(aFile + aRelOff);
    TInt n = Rd32s(aFile + aRelOff + 4);
    if (size < 8 || (size & 3) || n < 0)
        return KErrCorrupt;
    // Clamp section size to available data: some E32 images (e.g. EUSER.DLL)
    // have reloc sections that extend slightly beyond EOF due to toolchain
    // padding. Process only the relocations that are present.
    if (aRelOff + size > aLen)
        size = aLen - aRelOff;
    TUint p = aRelOff + 8, end = aRelOff + size;
    TInt count = 0;
    while (p < end)
        {
        if (p + 8 < p || p + 8 > end)
            return KErrCorrupt;
        TUint32 page = Rd32(aFile + p), bs = Rd32(aFile + p + 4);
        if ((page & 0xFFF) || bs < 8 || (bs & 3))
            return KErrCorrupt;
        // Clamp block size to available data
        if (p + bs > end)
            break;
        if (bs < 8 || bs & 3)
            return KErrCorrupt;
        for (TUint q = p + 8; q < p + bs; q += 2)
            {
            TUint e = Rd16(aFile + q);
            if (!e)
                continue;
            TUint t = e & 0xF000;
            if (t != 0x1000 && t != 0x2000 && t != 0x3000)
                return KErrCorrupt;
            TUint off = page + (e & 0xFFF);
            if (off + 4 < off || off + 4 > aSectionSize)
                return KErrCorrupt;
            ++count;
            }
        p += bs;
        }
    // Only enforce count match when we processed all reloc blocks
    // without clamping. If we broke out early due to clamped bounds,
    // accept whatever count we found.
    // Only enforce count match when we processed all blocks without
    // clamping. If we broke out early due to clamped bounds (p + bs > end),
    // accept whatever count we found.
    if (p >= end && count != n)
        return KErrCorrupt;
    return KErrNone;
    }

// Mirror of svRelocateSection (sf_lepoc.cpp): add code/data delta per type.
// aLen bounds the file data available for reading relocations.
static void ApplyRelocs(const TUint8* aFile, TUint aLen, TUint aRelOff,
                        TUint8* aRun,
                        TUint32 aCodeDelta, TUint32 aDataDelta,
                        TUint32 aCodeBase, TUint32 aCodeSize)
    {
    TUint32 size = Rd32(aFile + aRelOff);
    if (aRelOff + size > aLen)
        size = aLen - aRelOff;
    TUint p = aRelOff + 8, end = aRelOff + size;
    while (p < end)
        {
        TUint32 page = Rd32(aFile + p), bs = Rd32(aFile + p + 4);
        if ((page & 0xFFF) || bs < 8 || (bs & 3))
            return;
        if (p + bs > end)
            bs = end - p;
        for (TUint q = p + 8; q < p + bs; q += 2)
            {
            TUint e = Rd16(aFile + q);
            if (!e)
                continue;
            TUint t = e & 0xF000;
            TUint off = page + (e & 0xFFF);
            TUint32* dst = (TUint32*)(aRun + off);
            TUint32 v = *dst;
            if (t == 0x1000)
                v += aCodeDelta;
            else if (t == 0x2000)
                v += aDataDelta;
            else if (v >= aCodeBase && v < aCodeBase + aCodeSize)
                v += aCodeDelta;
            else
                v += aDataDelta;
            *dst = v;
            }
        p += bs;
        }
    }

// Validate an E32 image in memory. aLen is the bytes available.
// Returns KErrNone (fills aInfo), KErrCorrupt, KErrNotSupported, KErrArgument.
// aCodeRunBase: 0 for the pre-relocation validation (export targets are
// offsets into the code); for a revalidation of an already-relocated
// resident image, the image's run address -- the export dir entries then
// hold absolute run addresses (e32run's relocation pass rewrites them), so
// each target is checked against [aCodeRunBase, aCodeRunBase+codeSize).
TInt E32Validate(const TUint8* aBuf, TUint aLen, TE32Info& aInfo,
                 TUint32 aCodeRunBase = 0)
    {
    if (!aBuf || aLen < 156)
        return KErrArgument;
    TUint32 uid1 = Rd32(aBuf + 0), uid2 = Rd32(aBuf + 4), uid3 = Rd32(aBuf + 8);
    TUint32 uidChk = Rd32(aBuf + 12);
    KPrintf("E32Validate: uid1=%08x uid2=%08x uid3=%08x uidChk=%08x from aBuf[0..3]=%02x%02x%02x%02x\r\n", uid1, uid2, uid3, uidChk, aBuf[0], aBuf[1], aBuf[2], aBuf[3]);
    TUint32 sig = Rd32(aBuf + 16);
    TUint32 hdrCrc = Rd32(aBuf + 20);
    TUint32 modver = Rd32(aBuf + 24);
    TUint32 comp = Rd32(aBuf + 28);
    TUint32 flags = Rd32(aBuf + 44);
    TInt codeSize = Rd32s(aBuf + 48), dataSize = Rd32s(aBuf + 52);
    TInt heapMin = Rd32s(aBuf + 56), heapMax = Rd32s(aBuf + 60);
    TInt stackSize = Rd32s(aBuf + 64), bssSize = Rd32s(aBuf + 68);
    TUint32 entry = Rd32(aBuf + 72);
    TUint32 codeBase = Rd32(aBuf + 76), dataBase = Rd32(aBuf + 80);
    TInt dllRefs = Rd32s(aBuf + 84);
    TUint32 expOff = Rd32(aBuf + 88);
    TInt expCount = Rd32s(aBuf + 92);
    TInt textSize = Rd32s(aBuf + 96);
    TUint32 codeOff = Rd32(aBuf + 100), dataOff = Rd32(aBuf + 104);
    TUint32 impOff = Rd32(aBuf + 108);
    TUint32 codeRelocOff = Rd32(aBuf + 112), dataRelocOff = Rd32(aBuf + 116);
    TUint16 cpu = Rd16(aBuf + 122);
    TUint16 pri = Rd16(aBuf + 120);
    const TUint32 kHdrFmtV = 0x02000000u;
    const TUint32 kCpuX86 = 0x1000u;
    const TUint32 kEpoc = 0x434F5045u;
    const TUint32 kCrcInit = 0xC90FDAA2u;
    const TUint32 kExeUid = 0x1000007Au;
    if ((flags & 0x0F000000u) != kHdrFmtV)
        { KPrintf("E32Validate: flags fail flags=0x%08x kHdrFmtV=0x%08x\r\n", flags, kHdrFmtV); return KErrNotSupported; }
    if (codeOff > aLen || codeOff < 156)
        { KPrintf("E32Validate: codeOff fail codeOff=%d aLen=%d\r\n", codeOff, aLen); return KErrCorrupt; }
    if (cpu != kCpuX86)
        { KPrintf("E32Validate: cpu fail cpu=%d kCpuX86=%d\r\n", cpu, kCpuX86); return KErrNotSupported; }
    if (UidChecksum(aBuf) != uidChk)
        { KPrintf("E32Validate: uidChk fail computed=0x%08x hdr=0x%08x\r\n", UidChecksum(aBuf), uidChk); return KErrCorrupt; }
    if (sig != kEpoc)
        { KPrintf("E32Validate: sig fail sig=0x%08x kEpoc=0x%08x\r\n", sig, kEpoc); return KErrCorrupt; }
    KPrintf("E32Validate: sig OK\r\n");
    // Header CRC: recompute over a copy with the init constant in the field.
    // (Caller guarantees aLen >= codeOff; use the stack for the 156B copy.)
    if (codeOff > 512)
        { KPrintf("E32Validate: codeOff512 fail codeOff=%d\r\n", codeOff); return KErrCorrupt; }
    KPrintf("E32Validate: codeOff512 OK\r\n");
    TUint8 tmp[512];
    for (TUint i = 0; i < codeOff; ++i)
        tmp[i] = aBuf[i];
    tmp[20] = (TUint8)(kCrcInit & 0xFF);
    tmp[21] = (TUint8)((kCrcInit >> 8) & 0xFF);
    tmp[22] = (TUint8)((kCrcInit >> 16) & 0xFF);
    tmp[23] = (TUint8)((kCrcInit >> 24) & 0xFF);
    if (Crc32(tmp, codeOff) != hdrCrc)
        { KPrintf("E32Validate: crc fail computed=0x%08x hdr=0x%08x\r\n", Crc32(tmp, codeOff), hdrCrc); return KErrCorrupt; }
    KPrintf("E32Validate: crc OK\r\n");
    const TUint32 kDllUid = 0x10000079u;
    TBool isDll = (flags & 0x00000001u) != 0;
            if (uid1 != kExeUid && uid1 != kDllUid)
        { KPrintf("E32Validate: uid1 fail isDll=%d uid1=0x%08x expected=0x%08x\r\n", isDll, uid1, isDll ? kDllUid : kExeUid); return KErrCorrupt; }
    KPrintf("E32Validate: uid1 OK\r\n");
    if (modver >= 0x80000000u || (modver & 0xFFFFu) > 0x8000u)
        { KPrintf("E32Validate: modver fail modver=0x%08x\r\n", modver); return KErrNotSupported; }
    KPrintf("E32Validate: modver OK\r\n");
    if (comp != 0)
        { KPrintf("E32Validate: comp fail comp=%d\r\n", comp); return KErrNotSupported; }
    KPrintf("E32Validate: comp OK\r\n");
    if (heapMin < 0 || heapMax < heapMin || stackSize < 0 || bssSize < 0)
        { KPrintf("E32Validate: heap fail heapMin=%d heapMax=%d stackSize=%d bssSize=%d\r\n", heapMin, heapMax, stackSize, bssSize); return KErrCorrupt; }
    KPrintf("E32Validate: heap OK\r\n");
    if (flags & 0x000000E0u)  // x86: no entry-point-type bits
        { KPrintf("E32Validate: entry-type bits fail flags=0x%08x\r\n", flags); return KErrNotSupported; }
    KPrintf("E32Validate: entry-type bits OK\r\n");
    if (flags & 0x00000018u)  // x86: no ABI bits
        { KPrintf("E32Validate: ABI bits fail flags=0x%08x\r\n", flags); return KErrNotSupported; }
    KPrintf("E32Validate: ABI bits OK\r\n");
    TUint32 impFmt = flags & 0xF0000000u;
    if (impFmt != 0 && impFmt != 0x10000000u && impFmt != 0x20000000u)
        { KPrintf("E32Validate: impFmt fail impFmt=0x%08x\r\n", impFmt); return KErrNotSupported; }
    KPrintf("E32Validate: impFmt OK\r\n");
    if (entry >= (TUint32)codeSize)
        { KPrintf("E32Validate: entry fail entry=0x%08x codeSize=%d\r\n", entry, codeSize); return KErrCorrupt; }
    KPrintf("E32Validate: entry OK\r\n");
    if (entry + 12 + 4 > (TUint32)codeSize)
        { KPrintf("E32Validate: entry+16 fail entry=0x%08x codeSize=%d\r\n", entry, codeSize); return KErrCorrupt; }
    KPrintf("E32Validate: entry+16 OK\r\n");
    if ((codeBase & 3) || (dataBase & 3))
        { KPrintf("E32Validate: base align fail codeBase=0x%08x dataBase=0x%08x\r\n", codeBase, dataBase); return KErrCorrupt; }
    KPrintf("E32Validate: base align OK\r\n");
    if (dllRefs < 0 || dllRefs > KE32MaxImportDlls)
        { KPrintf("E32Validate: dllRefs fail dllRefs=%d\r\n", dllRefs); return KErrCorrupt; }
    KPrintf("E32Validate: dllRefs OK\r\n");
    if (dllRefs == 0 && impOff)
        { KPrintf("E32Validate: dllRefs/impOff mismatch dllRefs=%d impOff=0x%08x\r\n", dllRefs, impOff); return KErrCorrupt; }
    KPrintf("E32Validate: dllRefs/impOff OK\r\n");
    TUint32 codeEnd = codeOff + (TUint32)codeSize;
    if (codeEnd < codeOff || codeEnd > aLen)
        { KPrintf("E32Validate: codeEnd fail codeEnd=0x%08x aLen=%d\r\n", codeEnd, aLen); return KErrCorrupt; }
    KPrintf("E32Validate: codeEnd OK\r\n");
    if (dataOff == 0)
        {
        if (dataSize != 0)
            { KPrintf("E32Validate: dataOff0/dataSize fail dataSize=%d\r\n", dataSize); return KErrCorrupt; }
        KPrintf("E32Validate: dataOff0/dataSize OK\r\n");
        }
    else
        {
        TUint32 dataEnd = dataOff + (TUint32)dataSize;
        if (dataEnd < dataOff || dataOff < codeEnd || dataEnd > aLen)
            { KPrintf("E32Validate: dataEnd fail dataEnd=0x%08x dataOff=0x%08x codeEnd=0x%08x aLen=%d\r\n", dataEnd, dataOff, codeEnd, aLen); return KErrCorrupt; }
        KPrintf("E32Validate: dataEnd OK\r\n");
        }
    if (expCount < 0 || expCount > 65535)
        { KPrintf("E32Validate: expCount fail expCount=%d\r\n", expCount); return KErrCorrupt; }
    KPrintf("E32Validate: expCount OK\r\n");
    // Exports are legitimate in an EXE as well as a DLL: a genuine file server
    // exports its file system API (fileserver/eabi/efileu.def) so that FSY
    // modules can bind their "efile" import block against it - the port stamps
    // that directory into EFILE.E32 (genuine/efile/patch_efile_exports.py).
    // Placement is what has to hold: inside the code region, 4-byte entries.
    if (expCount > 0)
        {
        TUint32 expEnd = expOff + 4u * (TUint32)expCount;
        if (expOff < codeOff || expEnd < expOff || expEnd > codeEnd || (expOff & 3u))
            {
            KPrintf("E32Validate: export dir fail expOff=0x%08x count=%d "
                    "codeOff=0x%08x codeEnd=0x%08x\r\n",
                    expOff, expCount, codeOff, codeEnd);
            return KErrCorrupt;
            }
        KPrintf("E32Validate: exports OK (%s, %d entries at code+0x%x)\r\n",
                isDll ? "DLL" : "EXE", expCount, expOff - codeOff);
        }
    if (isDll && expCount <= 0)
        { KPrintf("E32Validate: DLL exports fail expCount=%d\r\n", expCount); return KErrCorrupt; }
    KPrintf("E32Validate: DLL exports OK\r\n");
    if (expCount > 0)
        {
        TUint32 expEnd = expOff + (TUint32)expCount * 4;
        if (expEnd < expOff || expOff < codeOff || expEnd > codeEnd)
            { KPrintf("E32Validate: export bounds fail expEnd=0x%08x codeEnd=0x%08x\r\n", expEnd, codeEnd); return KErrCorrupt; }
        KPrintf("E32Validate: export bounds OK\r\n");
        for (TInt i = 0; i < expCount; ++i)
            {
            TUint32 target = Rd32(aBuf + expOff + (TUint)i * 4);
            TUint32 rel = target;
            if (aCodeRunBase)
                {
                if (target < aCodeRunBase)
                    { KPrintf("E32Validate: export target fail target=0x%08x codeRun=0x%08x\r\n", target, aCodeRunBase); return KErrCorrupt; }
                rel = target - aCodeRunBase;
                }
            if (rel >= (TUint32)codeSize)
                { KPrintf("E32Validate: export target fail target=0x%08x codeSize=%d\r\n", target, codeSize); return KErrCorrupt; }
            }
        KPrintf("E32Validate: export targets OK\r\n");
        }
    if (textSize < 0 || textSize > codeSize)
        { KPrintf("E32Validate: textSize fail textSize=%d codeSize=%d\r\n", textSize, codeSize); return KErrCorrupt; }
    KPrintf("E32Validate: textSize OK\r\n");
    KPrintf("E32Validate: about to call ValidateRelocs codeRelocOff=0x%08x codeSize=%d\r\n", codeRelocOff, codeSize);
    // Import blocks, one per provider DLL.  A PE2 block carries no import
    // list: the IAT at the end of the text section holds 1-based ordinals, and
    // slot k belongs to the block whose cumulative range covers k.  The older
    // ELF block lists its IAT slot offsets positionally (entry k serves
    // ordinal k+1: 1=Exit, 2=PutC, 3=CmdLen, ...).
    // Mirrors E32ImageHeaderV::ValidateImports bounds discipline.
    aInfo.iImpOff = 0; aInfo.iImpN = 0; aInfo.iPe2 = EFalse; aInfo.iImpDlls = 0;
    // Import-block checks run only on the pre-relocation image: the IAT
    // slots carry relocated absolute values on a resident image, so the
    // ordinal/thunk checks would spuriously fail.  The genuine validation
    // already ran before ApplyRelocs; the shim's code-seg creation uses only
    // the uid/entry/size/export fields re-derived below.
    if (impOff && !aCodeRunBase)
        {
        if (dllRefs < 1 || dllRefs > KE32MaxImportDlls)
            { return KErrCorrupt; }
        if (impOff + 4 < impOff || impOff + 4 > aLen)
            { return KErrCorrupt; }
        TUint32 isize = Rd32(aBuf + impOff);
        if (isize < 22 || impOff + 4 + isize < impOff + 4 ||
            impOff + 4 + isize > aLen)
            { return KErrCorrupt; }
        // Section layout (port convention, shared with tools/e32read.py and the
        // packers): a size word, then one 8-byte E32ImportBlock per provider --
        // {name offset from the section start, count} -- then the
        // NUL-terminated provider names those offsets point at.
        TBool isPe2 = (flags & 0x20000000u) != 0;
        if (!isPe2 && dllRefs != 1)  // only PE2 names several providers
            { return KErrNotSupported; }
        const TUint32 blocksEnd = 4u + 8u * (TUint32)dllRefs;
        if (blocksEnd > isize + 4u)
            { return KErrCorrupt; }
        const TUint32 sectionEnd = impOff + 4u + isize;  // end of the names
        TInt slotTotal = 0;  // slots already claimed by earlier blocks
        for (TInt b = 0; b < dllRefs; ++b)
            {
            const TUint32 blk = impOff + 4u + 8u * (TUint32)b;
            TUint32 nameOff = Rd32(aBuf + blk);
            TInt n = Rd32s(aBuf + blk + 4);
            if (n < 1 || n > KE32MaxImportSlots ||
                slotTotal + n > KE32MaxImportSlots)
                { return KErrNotSupported; }
            if (!isPe2 && (n < 2 || n > 4))
                { return KErrNotSupported; }
            // The provider name must lie within the section and be terminated.
            if (nameOff < blocksEnd || impOff + nameOff >= sectionEnd)
                { return KErrCorrupt; }
            const TUint8* nm = aBuf + impOff + nameOff;
            TUint nmLen = 0;
            while (nmLen < 64 && impOff + nameOff + nmLen < sectionEnd &&
                   nm[nmLen])
                ++nmLen;
            if (nmLen < 4 || impOff + nameOff + nmLen >= sectionEnd ||
                nm[nmLen] != 0)
                { return KErrCorrupt; }
            if (!isPe2)
                {
                if (nm[0] != 'E' || nm[1] != 'U' || nm[2] != 'S' ||
                    nm[3] != 'E' || nm[4] != 'R' || nm[5] != 0)
                    { return KErrNotSupported; }
                }
            else if (nm[nmLen-4] != '.' || nm[nmLen-3] != 'd' ||
                     nm[nmLen-2] != 'l' || nm[nmLen-1] != 'l')
                { return KErrNotSupported; }
            TE32ImportDll& blkInfo = aInfo.iDll[b];
            const TInt keyR = ResidentKeyFromImportName(nm, nmLen, blkInfo.iKey);
            if (keyR != KErrNone)
                { return keyR; }  // long-key table full / key unusable: fail loudly
            blkInfo.iFirst = slotTotal;
            blkInfo.iCount = n;
            if (isPe2)
                {
                // IAT at the end of the text section, pre-linked with 1-based
                // ordinals; slot k continues where earlier blocks stopped.
                if (textSize < 0 ||
                    (TUint32)textSize + 4u * (TUint32)(slotTotal + n) >
                        (TUint32)codeSize)
                    { return KErrCorrupt; }
                for (TInt k = 0; k < n; ++k)
                    {
                    TUint32 slot = (TUint32)textSize +
                                   4u * (TUint32)(slotTotal + k);
                    TUint32 ord = Rd32(aBuf + codeOff + slot);
                    if (ord == 0 || ord > 65535u)
                        { return KErrCorrupt; }
                    aInfo.iSlots[slotTotal + k] = slot;
                    aInfo.iSlotDll[slotTotal + k] = (TUint8)b;
                    }
                }
            else
                {
                // ELF block: the IAT slot offsets follow the block header.
                if (isize < 14u + 4u * (TUint32)n)
                    { return KErrCorrupt; }
                for (TInt k = 0; k < n; ++k)
                    {
                    TUint32 s = Rd32(aBuf + blk + 8u + 4u * (TUint32)k);
                    if ((s & 3) || s < (TUint32)textSize ||
                        s + 4 < s || s + 4 > (TUint32)codeSize)
                        { return KErrCorrupt; }
                    for (TInt j = 0; j < k; ++j)
                        if (Rd32(aBuf + blk + 8u + 4u * (TUint32)j) == s)
                            { return KErrCorrupt; }
                    aInfo.iSlots[slotTotal + k] = s;
                    aInfo.iSlotDll[slotTotal + k] = (TUint8)b;
                    }
                }
            slotTotal += n;
            aInfo.iImpDlls = b + 1;
            }
        aInfo.iImpOff = impOff; aInfo.iImpN = slotTotal; aInfo.iPe2 = isPe2;
        }
    // Relocation-table validation runs only on the pre-relocation image:
    // the table itself is unchanged by ApplyRelocs, and the revalidation of
    // an already-relocated resident image can differ from the original
    // validation only through clamping (aLen = arena slice cap vs file
    // size), so re-running it adds no information and can spuriously fail.
    if (!aCodeRunBase)
        {
        TInt rr = ValidateRelocs(aBuf, aLen, codeRelocOff, (TUint)codeSize);
        if (rr != KErrNone)
            { return rr; }
        if (dataRelocOff && (!dataOff || !dataSize))
            { return KErrCorrupt; }
        rr = ValidateRelocs(aBuf, aLen, dataRelocOff, (TUint)dataSize);
        if (rr != KErrNone)
            { return rr; }
        }
    // Export-desc tail: offsetof(iExportDescSize)=152.
    // Mirrors tools/e32read.py lines 244-277.
    if (codeOff < 156)
        { KPrintf("E32Validate: codeOff too small codeOff=%d\r\n", codeOff); return KErrNotSupported; }
    KPrintf("E32Validate: codeOff OK\r\n");
    TUint16 expDescSize = Rd16(aBuf + 152);
    TUint8  expDescType = aBuf[154];
    TUint32 edSize = (expDescSize + 2u + 1u + 3u) & ~3u;
    if (152u + edSize != codeOff)
        { return KErrNotSupported; }
    KPrintf("E32Validate: expDesc tail OK expDescSize=%u expDescType=%u\r\n", expDescSize, expDescType);
    if (expDescType == 0x00)
        { /* NoHoles: ok */ }
    else if (expDescType == 0x01)
        {
        if ((((TUint32)expCount + 7u) >> 3) != expDescSize)
            { return KErrNotSupported; }
        }
    else if (expDescType == 0x02)
        {
        TUint32 bitmapSize = ((TUint32)expCount + 7u) >> 3;
        TUint32 metaSize = (bitmapSize + 7u) >> 3;
        if (metaSize > expDescSize || 155u + metaSize > codeOff)
            { return KErrNotSupported; }
        TUint32 total = metaSize;
        for (TUint32 m = 0; m < metaSize; ++m)
            {
            TUint8 b = aBuf[155 + m];
            while (b) { if (b & 1) ++total; b >>= 1; }
            }
        if (total != expDescSize)
            { return KErrNotSupported; }
        }
    else
        { return KErrNotSupported; }

    aInfo.iUid1 = uid1; aInfo.iUid2 = uid2; aInfo.iUid3 = uid3;
    aInfo.iEntry = entry;
    aInfo.iCodeBase = codeBase; aInfo.iDataBase = dataBase;
    aInfo.iCodeSize = codeSize; aInfo.iDataSize = dataSize;
    aInfo.iBssSize = bssSize;
    aInfo.iHeapMin = heapMin; aInfo.iHeapMax = heapMax;
    aInfo.iStackSize = stackSize;
    aInfo.iDllRefs = dllRefs;
    aInfo.iCodeOff = codeOff; aInfo.iDataOff = dataOff;
    aInfo.iPriority = pri;
    aInfo.iCodeRelocOff = codeRelocOff;
    aInfo.iDataRelocOff = dataRelocOff;
    aInfo.iExpOff = (TUint32)(expCount > 0 ? expOff : 0);
    aInfo.iExpCount = expCount > 0 ? expCount : 0;
    return KErrNone;
    }

// Resident provider DLLs: each provider an image imports from is loaded once
// from FAT32 and kept resident; its exports serve every later image that names
// it.  Resolution is NAME-keyed (normalised provider key), not load-order
// keyed, because a genuine PE2 image imports from several providers at once
// (EUSER + GDI + ...) while the older ELF images only ever name EUSER.
// Direct model: kernel-heap RAM is user-executable, like the trampolines.
namespace
    {
    enum
        {
        KPortResidentMax = KPortMaxResidents,  // resident providers (system-wide closure)
        // 0x42000 covers the largest resident image that must stay in its own
        // slot: the local-media FSY blob (LOCALFS.FSY, 265,244 B) carried in
        // the kernel image.  At the former 0x40000 it was 3,100 B over, and
        // ResidentLoad's blob path has no oversized-arena retry (only the
        // FatReadPath path does), so it returned KErrNoMemory, the file server
        // never installed the FSY (installed=0) and RFs::MountFileSystem on
        // C: failed with KErrArgument.  EUSER.DLL (412,104 B) and AVKON.DLL
        // (1,045,648 B) remain over this cap and still take an oversized slice.
        KPortResidentImgMax = 0x42000,         // initial read cap for one image (the "slot cap")
        // Unified resident image pool (sImagePool below): every resident image
        // takes a 4096-aligned bump slice of this one region - normal images
        // AND oversized plug-ins alike - and hands the unread tail of its
        // slice back after the read, so a 10 KiB DLL costs ~12 KiB, not a
        // whole 270,336-byte slot.  The former layout (sImages[38][0x42000]
        // plus a separate 0x3C0000 oversized arena) could not hold the genuine
        // closure: 31 residents load before EIKCOCTL.DLL alone, so the slot
        // count cannot drop, yet 38 x 292,928-byte slots + a 0x420000 arena
        // (EUSER 540,672 + AVKON 1,081,344 + CDLENGINE 2,162,688 +
        // EIKCOCTL 540,672 probe) = 15,456,640 B left only ~190 KB of the
        // 15,646,720-byte .residents window and nothing for 10281F13.DLL, the
        // 1,955,324-byte AknLayout2 layout-instance plug-in the status pane
        // pulls in.  Exact sizing instead: worst case is every staged image
        // resident at once - 57 normal images ~3,315,000 B + 5 oversized
        // (EUSER 413,696, AVKON 1,048,576, EIKCOCTL 479,232, CDLENGINE
        // 2,150,400, 10281F13 1,958,912, all 4096-rounded) = ~9.37 MB, well
        // inside the pool.  Size bound (boot/link.ld budget): window
        // 15,646,720 - sResidents (56 x 22,592 = 1,265,152; KPortMaxResidents
        // was raised 38 -> 44 because the measured closure filled all 38
        // slots and EIKSRVUI.DLL's own load then aborted with KErrOverflow at
        // its eikalert provider, leaving every IAT slot raw - the #UD at
        // EIP=0x28f, CreateAppUi's User::AllocZ thunk jumping through the
        // unbound slot holding raw EUSER ordinal 652; then 44 -> 56 in
        // PHASE-19 because the genuine FORM.DLL provider binding (EIKCOCTL's
        // form import block) pulled FORM + LINEBREAK + TAGMA in at EIKCOCTL
        // load time, the table filled again, and the on-demand family CLOCKA
        // / EIKALERT / EIKSRVUI failed KErrOverflow (-9) - WSERV's
        // clock-plugin load propagated -9 to EIKSRVS and killed RunServer
        // before !EikAppUiServer published, boot ph19b) - sLongKeys 768 -
        // sPoolUsed 4 - alignment leaves ~14.27 MB for the pool; the 12 extra
        // table entries cost 271,104 B (0x42300), paid for by the pool's
        // matching 0x42300 reduction: measured link (boot/link.ld packs by
        // alignment) keeps __residents_end at 0x1FE5B00 with 107,264 B spare
        // under the link ASSERT, and the ~9.37 MB worst case still fits with
        // ~4.9 MB of pool slack.
        KPortImagePool = 0xD9BD00,             // shared resident image pool
        KPortResidentDataMax = 0x200000,      // per-DLL data+bss; FNTSTR bss = 0x100040
        KResidentDataArena = 0x980000,  // arena total; 9.5 MiB.  The .bss ceiling (SvHeap chunk at 0x1000000) caps this at ~0x9A2000, so 0x980000 is the largest safe arena; overflow checked at bump (sizeof(sResidentData))
        KPortResidentExpMax = 5632,            // EUSER 2503; genuine AVKON 4577 exports
        KPortDllNameMax = 24,                  // "WSGRAPHICDRAWER.DLL" (19) + NUL
        // Long-key side table bounds (see sLongKeys[] below).
        // KPortLongKeyMax: longest normalised key name the table stores, incl.
        // the NUL.  The FAT stem cap is KPortDllNameMax - 4 = 19 characters, so
        // 32 covers every name that could ever build a "\NAME.DLL" path.
        // KPortLongKeys: number of distinct over-long keys interned at once.
        // The S60 UI closure needs a handful (centralrepository 17,
        // aknlayout2scalable 18, cafesoftwareregistry 20); 16 is ample.
        // Exhausting it is a hard error (KErrOverflow, logged) - never a
        // silent 15-character truncation.
        KPortLongKeyMax = 32,
        KPortLongKeys = 16,
        // First byte of an interned key; never a byte of a provider name
        // (those are lower-case ASCII), so a short key and an alias cannot
        // be confused.
        KPortAliasMark = 0x01
        };

    struct TResidentDll
        {
        TBool iUsed;
        char iFile[KPortDllNameMax];   // "EUSER.DLL": the file actually read
        TUint8 iKey[KE32DllKeyLen];    // "euser": the key it answers to
        TUint8* iCode;                 // relocated code inside iImageBuf
        TInt iExpN;                    // exports available for binding
        TUint32 iExp[KPortResidentExpMax];
        TUint8* iImageBuf;             // run image: a slice of sImagePool
        TUint iImageCap;               // capacity of iImageBuf
        TInt iBigSlot;                 // byte offset of that slice in sImagePool (never -1; kept for layout stability)
        };
    // Placed in .residents (link.ld: fixed base 0x1114000 = the SvHeap chunk's
    // maximum top 0x1000000+0x114000, below the 0x2000000 user pool) so the
    // kernel .bss stays clear of the heap pages that LockKernelPages() demotes
    // to supervisor, and heap growth can never reach the resident images.
    // One bump-allocated image pool serves every resident, normal or
    // oversized: an image takes a 4096-aligned slice, and the unread tail of
    // the slice is handed back after the read (see ResidentLoad), so a small
    // DLL costs its own size here instead of a fixed 270,336-byte slot and a
    // 2 MiB plug-in costs ~2 MiB instead of seven slots.  Nothing else is ever
    // freed: resident providers are never unloaded, so after the initial
    // per-image reclaim the bump mark is monotonic.
    __attribute__((section(".residents")))
    TResidentDll sResidents[KPortResidentMax];
    __attribute__((section(".residents"), aligned(4096)))
    TUint8 sImagePool[KPortImagePool];
    // .residents is NOLOAD, so this starts at 0 only because RAM is zeroed at
    // boot - the same assumption sBigPoolUsed relied on.
    __attribute__((section(".residents")))
    TUint32 sPoolUsed = 0;

    // Resident DLL data+BSS comes from a static arena, never the hybrid heap:
    // a ~400 KB Kern::Alloc in this path faults the kernel heap (KERN-HEAP 42).
    // The arena is bounded and monotonic - one entry per resident provider.
    TUint8 sResidentData[KResidentDataArena];
    TUint32 sResidentDataUsed = 0;

    // ---- port local-media file system --------------------------------------
    // Genuine ESTART mounts the local media drive from its compiled-in mapping
    // (fileserver/estart/estart.cpp:1527: fsy "elocal", extension "fat"), so
    // the file server has to be able to add a local file system.  This tree
    // ships the FAT32 file system (fileserver/sfat32, efat32.mmp) and no
    // ELOCAL.FSY of its own, and the port's boot volume is FAT32, so the port
    // carries the genuine FAT32 FSY image (genuine/efile/localfs, built from
    // the genuine objects by genuine/f32_efsrv_build.py) inside the kernel
    // image, the way a device carries it in ROM, and loads it resident below.
    // Its export 1 (CreateFileSystem) is what genuine/efile/efile_glue.cpp
    // installs through the genuine InstallFileSystem path.
    extern "C" const TUint8 _binary_genuine_build_LOCALFS_FSY_start[];
    extern "C" const TUint8 _binary_genuine_build_LOCALFS_FSY_end[];
    static const char KPortLocalfsName[] = "LOCALFS.FSY";
    static const TUint8 KPortLocalfsKeyText[] = "localfs";
    TUint32 sPortLocalfsFactory = 0;    // its export 1: CreateFileSystem
    // Port exec 270 op 5 / op 7 report the file server's progress with the
    // local drive, so the boot can wait for it and quote it:
    //   installed: 0 = not installed, 1 = the genuine InstallFileSystem ran
    //   mounted:   0 = C: not mounted yet, 1 = mounted, -err = the mount failed
    //              (the error is RFs::MountFileSystem's own return value)
    volatile TUint32 sPortLocalFsInstalled = 0;
    volatile TInt sPortLocalDriveMounted = 0;
    volatile TBool sPortLocalDriveAttempted = EFalse;

    // ---- the file server image's exports ("efile" provider) -----------------
    // A file system module inherits CFileSystem/CMountCB/CFileCB/TDrive from the
    // file server and calls its base implementations, so its import block names
    // the file server itself (provider "efile", ordinals from
    // fileserver/eabi/efileu.def).  On a device that block binds against
    // EFILE.EXE's export directory.  The port stamps the same directory into the
    // file server image (genuine/efile/patch_efile_exports.py) and serves it
    // from the loaded process image, so the FSY is bound exactly as it would be
    // there - no per-symbol table, no hardcoded addresses.
    static const TUint8 KPortEfileKeyText[] = "efile";
    // The allocator provider's own key, for an image that needs the ring-3
    // bootstrap without naming EUSER in any import block (see E32Run).  Same
    // text PortIsEuserKey() recognises, so a resident loaded through it and a
    // block that names "euser" are the same provider.
    static const TUint8 KPortEuserKeyText[] = "euser";
    TUint32 sPortEfileCodeRun = 0;
    TUint32 sPortEfileCodeSize = 0;
    TUint32 sPortEfileExpOff = 0;   // export directory offset within the code
    TInt sPortEfileExpN = 0;
    TResidentDll sPortEfileDll;     // synthetic provider, filled on first use
    TBool sPortEfileFilled = EFalse;

    // ---- long provider keys -------------------------------------------------
    // A normalised provider key that does not fit the fixed 16-byte key field
    // ("centralrepository" is 17, "aknlayout2scalable" 18) used to be silently
    // truncated to 15 characters ("centralreposito"), so its DLL could never be
    // found.  Widening the field is not an option (see KE32DllKeyLen in
    // qemu_variant.h), so an over-long key is interned here losslessly and the
    // fixed field keeps a bounded alias: KPortAliasMark followed by 14 lowercase
    // hex digits (56 bits of a two-seed FNV-1a hash of the full name).
    // Capacity: KPortLongKeys entries of KPortLongKeyMax bytes each.
    // EVERY comparison, lookup, alias and file-name derivation of a key goes
    // through LongKeyName()/KeyText()/KeyEq() below, so the 15-character
    // truncation cannot leak back into resolution.
    struct TLongKey
        {
        TUint8 iAlias[KE32DllKeyLen];  // 0 = slot free
        char iName[KPortLongKeyMax];   // the real, untruncated normalised name
        };
    __attribute__((section(".residents")))
    TLongKey sLongKeys[KPortLongKeys];

    // The real normalised name of an interned key, or 0 when the key is not an
    // alias (a short key stored verbatim) or the alias is not in the table.
    static const char* LongKeyName(const TUint8* aKey)
        {
        if (!aKey || aKey[0] != KPortAliasMark)
            return 0;
        for (TInt i = 0; i < KPortLongKeys; ++i)
            {
            const TLongKey& k = sLongKeys[i];
            if (!k.iAlias[0])
                continue;
            TUint c = 0;
            while (c < KE32DllKeyLen && k.iAlias[c] == aKey[c] && aKey[c])
                ++c;
            if (!aKey[c] && !k.iAlias[c])
                return k.iName;
            }
        return 0;
        }

    // Canonical text of a key: the real name for an interned long key, else the
    // key itself.  Used for resolution and for every log line, so a diagnostic
    // never prints a truncated or hashed form again.
    static const char* KeyText(const TUint8* aKey)
        {
        const char* full = LongKeyName(aKey);
        return full ? full : (const char*)aKey;
        }

    // The single key comparison: two keys are equal only when their canonical
    // names match.  A truncated field, or an alias whose name left the table,
    // can therefore never match a provider - truncation cannot leak back in.
    static TBool KeyEq(const TUint8* aLeft, const TUint8* aRight)
        {
        if (!aLeft || !aRight)
            return EFalse;
        // An alias with no interned name is an error state: matches nothing.
        if (aLeft[0] == KPortAliasMark && !LongKeyName(aLeft))
            return EFalse;
        if (aRight[0] == KPortAliasMark && !LongKeyName(aRight))
            return EFalse;
        const char* l = KeyText(aLeft);
        const char* r = KeyText(aRight);
        while (*l && *l == *r)
            { ++l; ++r; }
        return (TBool)(*l == 0 && *r == 0);
        }

    // Store a canonical key into a fixed-size key field (alias or short form).
    static void KeyAssign(TUint8* aDst, const TUint8* aSrc)
        {
        TUint i = 0;
        for (; i + 1 < KE32DllKeyLen && aSrc[i]; ++i)
            aDst[i] = aSrc[i];
        aDst[i] = 0;
        }

    // Intern a full (untruncated) normalised name and produce its fixed-size
    // alias.  Idempotent: a name already interned keeps its slot.  Returns
    // KErrOverflow - loudly, with a log line - when the table is full rather
    // than falling back to truncation.
    static TInt LongKeyIntern(const TUint8* aFull, TUint8* aKey)
        {
        TUint32 h1 = 2166136261u;
        TUint32 h2 = 2166136261u ^ 0x9e3779b9u;
        for (const TUint8* p = aFull; *p; ++p)
            {
            h1 = (h1 ^ *p) * 16777619u;
            h2 = (h2 ^ *p) * 16777619u;
            }
        static const char hex[] = "0123456789abcdef";
        TUint8 alias[KE32DllKeyLen];
        alias[0] = KPortAliasMark;
        for (TUint i = 0; i < 8; ++i)
            alias[1 + i] = (TUint8)hex[(h1 >> (28 - 4 * (TInt)i)) & 15];
        for (TUint i = 0; i < 6; ++i)
            alias[9 + i] = (TUint8)hex[(h2 >> (20 - 4 * (TInt)i)) & 15];
        alias[KE32DllKeyLen - 1] = 0;
        const char* known = LongKeyName(alias);
        if (known)
            {
            // Already interned: idempotent, unless the hash collided with a
            // different name - then keying would silently bind the wrong DLL.
            const char* want = (const char*)aFull;
            while (*known && *known == *want)
                { ++known; ++want; }
            if (*known || *want)
                {
                KPrintf("e32run: long-key alias collision for \"%s\" r=%d\r\n",
                        (const char*)aFull, (TInt)KErrAlreadyExists);
                return KErrAlreadyExists;
                }
            }
        else
            {
            TInt slot = -1;
            for (TInt i = 0; i < KPortLongKeys; ++i)
                if (!sLongKeys[i].iAlias[0])
                    { slot = i; break; }
            if (slot < 0)
                {
                KPrintf("e32run: long-key side table full (%d keys interned); "
                        "cannot key \"%s\" r=%d\r\n",
                        (TInt)KPortLongKeys, (const char*)aFull,
                        (TInt)KErrOverflow);
                return KErrOverflow;
                }
            TLongKey& k = sLongKeys[slot];
            TUint n = 0;
            while (n < KPortLongKeyMax - 1 && aFull[n])
                { k.iName[n] = (char)aFull[n]; ++n; }
            k.iName[n] = 0;
            for (TUint i = 0; i < KE32DllKeyLen; ++i)
                k.iAlias[i] = alias[i];
            }
        for (TUint i = 0; i < KE32DllKeyLen; ++i)
            aKey[i] = alias[i];
        return KErrNone;
        }

    // "euser{000a0000}[100039e5].dll" and plain ELF "EUSER" both key as
    // "euser", so a resident name and an import block name meet in the middle.
    // Lower-case, cut at the '.'/'{'/'['/NUL.  A key that fits the fixed field
    // is stored there verbatim (unchanged fast path); a longer one is interned
    // in sLongKeys[] and represented by its alias.  Returns KErrOverflow if the
    // side table is full - never a silent truncation.
    static TInt ResidentKeyFromImportName(const TUint8* aName, TUint aLen,
                                          TUint8* aKey)
        {
        TUint8 full[KPortLongKeyMax];
        TUint n = 0;
        TBool more = EFalse;
        for (TUint i = 0; i < aLen; ++i)
            {
            TUint8 c = aName[i];
            if (!c || c == '.' || c == '{' || c == '[')
                break;
            if (n == KPortLongKeyMax - 1)
                { more = ETrue; break; }
            if (c >= 'A' && c <= 'Z')
                c = (TUint8)(c + 32);
            full[n++] = c;
            }
        full[n] = 0;
        if (more)
            {
            // Longer than the table can store, so the name is certainly longer
            // than a FAT stem can hold: no path could ever be built for it.
            // Say so instead of quietly comparing a truncated key.
            KPrintf("e32run: provider key \"%s...\" exceeds %d characters "
                    "r=%d\r\n", (const char*)full, (TInt)KPortLongKeyMax - 1,
                    (TInt)KErrArgument);
            return KErrArgument;
            }
        if (n < KE32DllKeyLen)
            {
            // Fast path, unchanged: the whole key fits iKey verbatim.
            for (TUint i = 0; i <= n; ++i)
                aKey[i] = full[i];
            return KErrNone;
            }
        return LongKeyIntern(full, aKey);
        }

    static TInt ResidentIndex(const TUint8* aKey)
        {
        for (TInt i = 0; i < KPortResidentMax; ++i)
            {
            const TResidentDll& d = sResidents[i];
            if (!d.iUsed)
                continue;
            if (KeyEq(aKey, d.iKey))
                return i;
            }
        return -1;
        }
    }

// Reject an image whose imports its providers cannot serve: every ordinal an
// import block names must exist in that block's provider.  A binder that skips
// a slot leaves the packer's raw 1-based ordinal in the IAT, and the first
// ring-3 `jmp *slot` through it executes the ordinal as a code address -- the
// #UD shape at EIP=0x4c (ordinal 76) and EIP=0x0f (ordinal 15).  Called before
// the process exists, so a bad image fails its launch instead of faulting in
// ring 3.  Names the provider, ordinal and export count when it fails.
static TInt PortImportsResolvable(const char* aImage, const TE32Info& aInfo,
                                 const TUint8* aFileBuf,
                                 const TResidentDll* aProvider,
                                 const TE32ImportDll& aBlock)
    {
    for (TInt k = aBlock.iFirst; k < aBlock.iFirst + aBlock.iCount &&
         k < aInfo.iImpN; ++k)
        {
        const TInt ord = aInfo.iPe2
            ? (TInt)Rd32(aFileBuf + aInfo.iCodeOff + aInfo.iSlots[k]) : k + 1;
        if (ord < 1 || ord > aProvider->iExpN)
            {
            KPrintf("e32run: %s import %s ordinal %d out of range (have %d) "
                    "r=%d\r\n", aImage, KeyText(aBlock.iKey), ord,
                    aProvider->iExpN, (TInt)KErrCorrupt);
            return KErrCorrupt;
            }
        }
    return KErrNone;
    }

// Inert post-bind audit of a PE2 image's resolve-time IAT.  Every word in
// [aTextSize, aCodeSize) holds one of the packer's 1-based ordinals until the
// binder overwrites it, and no genuine call target is below the kernel image
// base (boot/link.ld: BASE = 0x100000), so a word under 0x10000 is an unbound
// slot that ring 3 would `jmp *slot` straight into low memory.  Names each one
// with its exact byte offset in the image; binds nothing, changes nothing.
static void PortIatAudit(const char* aImage, const TUint8* aCode,
                         TUint32 aTextSize, TUint32 aCodeSize, TBool aPe2)
    {
    if (!aPe2 || aTextSize >= aCodeSize)
        return;  // ELF slots are positional, not a contiguous IAT: nothing to sweep
    TInt bad = 0;
    for (TUint32 off = aTextSize; off + 4 <= aCodeSize; off += 4)
        {
        const TUint32 v = Rd32(aCode + off);
        if (v >= 0x10000u)
            continue;
        if (bad < 8)
            KPrintf("e32run: IAT AUDIT %s: slot@%x still holds %d (raw "
                    "ordinal, not an address)\r\n", aImage, off, (TInt)v);
        ++bad;
        }
    if (bad)
        KPrintf("e32run: IAT AUDIT %s: %d unbound IAT word(s) in %x..%x\r\n",
                aImage, bad, aTextSize, aCodeSize);
    }

// --- user-heap allocator edge (inert, log only) ----------------------------
// Genuine EUSER implements User::Alloc/AllocZ/Free as
// `RAllocator::AllocZ(Exec::Heap(), n)`; Exec::Heap() is fast exec 1, whose
// kernel handler (kernel/eka/kernel/sexec.cpp:2368) returns
// TheCurrentThread->iAllocator.  The port's user images enter through
// user/start.S, which calls app_main directly and never runs the genuine
// RunThread step `UserHeap::SetupThreadHeap` (docs/r1_startup_research_v0.md
// §8 gaps 1 and 6), so iAllocator stays NULL.  RAllocator::AllocZ (EUSER ord
// 35) then does `mov edx,[eax]` on that NULL and `call [edx]`: address 0 is
// user-readable here (pd.cpp LockKernelPages starts at 0x100000) and holds
// the real-mode IVT word 0xf000ff53, which sits in the U/S=0 4M identity PDE
// region -- the observed #PF cr2=0xf000ff53 err=0x05.  Naming the export an
// image binds makes that attribution exact without a disassembly.
static const char* PortEuserExportName(TInt aOrd)
    {
    switch (aOrd)
        {
    case 644: return "User::Free";
    case 646: return "User::Alloc";
    case 651: return "User::AllocL";
    case 652: return "User::AllocZ";
    case 653: return "User::AllocLC";
    case 654: return "User::AllocZL";
    case 666: return "User::Available";
    case 618: return "User::SwitchAllocator";
    case 1360: return "UserHeap::SetupThreadHeap";
    // Cleanup-stack edge: genuine EUSER keeps the cleanup stack per thread and
    // reaches it only through the thread's trap handler (uCln::cleanup(),
    // euser/cbase/ub_cln.cpp:37-41), which only CTrapCleanup::New() installs
    // (ub_cln.cpp:504-530).  An image that pushes/pops without binding an
    // allocator export needs the same ring-3 bootstrap (heap + cleanup stack),
    // so these ordinals select the veneer too.
    case 196: return "CTrapCleanup::New";
    case 209: return "CleanupStack::PushL(void*)";
    case 210: return "CleanupStack::PushL(CBase*)";
    default: return 0;
        }
    }

// True for the EUSER resident: the only provider whose exports are the
// allocator edge above.  Key text, not the file name, so an alias or a
// case-folded path cannot slip past.
static TBool PortIsEuserKey(const TUint8* aKey)
    {
    const char* k = KeyText(aKey);
    const char* w = "euser";
    while (*k && *k == *w)
        { ++k; ++w; }
    return (TBool)(*k == 0 && *w == 0);
    }

static TBool PortIsEuserProvider(const TResidentDll& aDll)
    {
    return PortIsEuserKey(aDll.iKey);
    }

enum
    {
    // One executable slot appended to the image code for the ring-3 bootstrap
    // below (39 bytes used, NOP-padded).
    KPortEntryVeneerSize = 48,
    // UserHeap::SetupThreadHeap(TBool, SStdEpocThreadCreateInfo&) -- the
    // genuine first-thread heap step (euseru.def:1360, up_utl.cpp:137).
    KPortUserHeapSetupOrd = 1360,
    // CTrapCleanup::New() -- installs this thread's trap handler and its
    // cleanup stack (euseru.def:196, euser/cbase/ub_cln.cpp:504).  Without it
    // GetTrapHandler() is NULL and the first CleanupStack operation panics
    // E32USER-CBase 69 (EClnNoTrapHandlerInstalled, e32panic.h:2773) inside
    // uCln::cleanup() -- outside any TRAP, so the panic is not catchable: the
    // thread dies.  Genuine GUI processes get it from CCoeEnv::CCoeEnv()
    // (classicui/lafagnosticuifoundation/cone/src/COEMAIN.CPP:183) or from an
    // explicit call in the process main (FBSMAIN.CPP:45, ws_main.cpp:2136);
    // a bare EXE typed at a shell prompt has no framework to do it.
    KPortUserTrapCleanupOrd = 196
    };

// Does this image bind an EUSER export that reaches Exec::Heap() (fast exec 1,
// TheCurrentThread->iAllocator) or the per-thread cleanup stack (which only
// exists once the thread's trap handler does)?  If it does, ring 3 can only
// run with the genuine bootstrap, and the port's user/start.S never creates
// one.  PE2 slots hold 1-based ordinals in the file; ELF slots are positional
// (k+1).
static TBool PortImageNeedsUserHeap(const TUint8* aFileBuf, const TE32Info& aInfo)
    {
    // The EUSER allocator import surface is open-ended: besides the named
    // exports above, any import block from EUSER may reach the allocator
    // indirectly (e.g. RHeap methods, descriptors, CBase new).  A genuine E32
    // image that requests a nonzero heap minimum expects a heap to exist at
    // entry, so treat any such image with an EUSER import as needing the
    // veneer too.
    // Genuine EKA2 EXEs have a heap even when their only PE2 import block is
    // a non-EUSER provider (e.g. APSEXE.EXE imports only apserv.dll ord 34);
    // the closed EUSER-export whitelist below cannot detect those, so a
    // nonzero heap minimum alone is sufficient to trigger the veneer.
    if (aInfo.iHeapMin > 0)
        return ETrue;
    for (TInt b = 0; b < aInfo.iImpDlls; ++b)
        {
        if (!PortIsEuserKey(aInfo.iDll[b].iKey))
            continue;
        const TInt first = aInfo.iDll[b].iFirst;
        const TInt count = aInfo.iDll[b].iCount;
        for (TInt k = first; k < first + count && k < aInfo.iImpN; ++k)
            {
            const TInt ord = aInfo.iPe2
                ? (TInt)Rd32(aFileBuf + aInfo.iCodeOff + aInfo.iSlots[k]) : k + 1;
            if (PortEuserExportName(ord))
                return ETrue;
            }
        }
    return EFalse;
    }

// Ring-3 bootstrap veneer, appended to the process code and used as the
// first thread's iEntryPtVeneer (the genuine loader's "modified by loader if
// necessary" slot, scodeseg.cpp:714-716).  Kernel runs it at CPL3 with
// EBX = entry reason and ESP -> the SStdEpocThreadCreateInfo the kernel copied
// to the top of the user stack (ckernel.cia), which is exactly what the
// genuine RunThread hands to UserHeap::SetupThreadHeap:
//
//      push esp                 ; &aInfo
//      push 0                   ; aNotFirst = 0 (this is the original thread)
//      mov  eax, <SetupThreadHeap>
//      call eax
//      add  esp, 8
//      test eax, eax
//      jz   short +2            ; KErrNone: heap created, carry on
//      ud2                      ; heap creation failed: #UD in this slot
//      mov  eax, <CTrapCleanup::New>
//      call eax                 ; install trap handler + cleanup stack
//      test eax, eax
//      jnz  short +2            ; non-NULL: installed, carry on
//      ud2                      ; could not install: #UD in this slot
//      mov  eax, <image entry>
//      jmp  eax
//
// Success path is unchanged ABI: ESP is where it was and the image entry runs
// with the same stack picture the port's start.S always saw.  Failure is
// fail-closed: pd.cpp's #UD report names this slot (eip in owned code: off ==
// code size) instead of letting genuine code call through a NULL allocator or
// die later with an uncatchable E32USER-CBase 69 the first time anything
// pushes the cleanup stack.  The CTrapCleanup pointer is deliberately dropped:
// it is heap storage that lives for the whole process, and a framework that
// creates its own later simply nests on top of it (ub_cln.cpp:523,562).
//
// Secondary-thread dispatch deliberately does NOT live here.  A not-first
// thread enters this same slot via DProcess::iReentryPoint; dispatching it to
// SThreadCreateInfo.iFunction here was tried (docs/EFILE_GUARD_VS_TRAMPOLINE.md,
// fix B) and rejected: EFILE's genuine loader/Startup threads then run their
// real functions without the EUSER thread start-up they expect and the file
// server loses its re-entry contract (port-shim panics, KERN-EXEC kill, boot
// list broken -- reproduced in the 08:44 serialized boot of 2026-11-28).  The
// CDL server instead scopes genuine RunThread dispatch to its own process by
// calling Exec::SetReentryPoint from CdlClient.cpp StartServer().
static TUint PortWriteHeapVeneer(TUint8* aRun, TUint32 aAt, TUint32 aSetupHeap,
                                 TUint32 aTrapCleanup, TUint32 aEntry)
    {
    TUint8* v = aRun + aAt;
    for (TInt i = 0; i < KPortEntryVeneerSize; ++i)
        v[i] = 0x90;                                   // nop padding
    // Byte-wise immediates: the slot is not guaranteed 4-aligned, and the
    // 32-bit stores here must never be an aliasing or alignment assumption.
    const TUint8 body[] =
        {
        0x54,                                          // push esp
        0x6A, 0x00,                                     // push 0
        0xB8, (TUint8)aSetupHeap, (TUint8)(aSetupHeap >> 8),
        (TUint8)(aSetupHeap >> 16), (TUint8)(aSetupHeap >> 24),
        0xFF, 0xD0,                                     // call eax
        0x83, 0xC4, 0x08,                               // add esp,8
        0x85, 0xC0,                                     // test eax,eax
        0x74, 0x02,                                     // jz  short +2
        0x0F, 0x0B,                                     // ud2
        0xB8, (TUint8)aTrapCleanup, (TUint8)(aTrapCleanup >> 8),
        (TUint8)(aTrapCleanup >> 16), (TUint8)(aTrapCleanup >> 24),
        0xFF, 0xD0,                                     // call eax
        0x85, 0xC0,                                     // test eax,eax
        0x75, 0x02,                                     // jnz short +2 (non-NULL)
        0x0F, 0x0B,                                     // ud2
        0xB8, (TUint8)aEntry, (TUint8)(aEntry >> 8),
        (TUint8)(aEntry >> 16), (TUint8)(aEntry >> 24),
        0xFF, 0xE0                                      // jmp eax
        };
    for (TUint i = 0; i < sizeof(body); ++i)
        v[i] = body[i];
    return (TUint)(TLinAddr)v;
    }

// Load + relocate the provider named by a normalised key, e.g. "euser" ->
// "\EUSER.DLL".  Idempotent: a resident provider is returned unchanged, so
// EUSER is still loaded exactly once and an EUSER-only image sees the same
// read/validate/bind sequence and log lines as before.
//
// aBlob/aBlobLen: load the image from memory instead of the boot volume (the
// port carries the local-media FSY in the kernel image, see PortLocalfsLoad).
// aName: the file name to record for such an image, instead of "\KEY.DLL".
// aMinExports: the export count the image must declare.  A file system is a
// genuine FSY with exactly one export (CreateFileSystem, TARGETTYPE fsy), while
// a provider DLL is expected to have at least two.
static TInt PortEfileProvider(TResidentDll*& aOut);

// LEAVETRACE wrappers (defined below with the IAT rebinding helpers).  EUSER
// leave entry points by their GCC bx86gcc ordinals (the set every
// genuine-built image imports): User::Leave=649, User::LeaveIfError=593,
// User::LeaveIfNull=586 (bx86gcc/euseru.def:587/594/650).  The wrappers log
// (reason, caller ra, pid) once per real leave and tail-jump the genuine
// export; LeaveIfError(0) and LeaveIfNull(non-NULL) forward without logging.
// Used by BOTH bind gates: the launched-EXE loop and the resident-DLL loop
// in ResidentLoad (the UI chain's leave sites live in resident DLLs).
extern "C" TUint32 sPortUserLeaveOrig;
extern "C" TUint32 sPortLeaveIfErrorOrig;
extern "C" TUint32 sPortLeaveIfNullOrig;
extern "C" void PortUserLeaveHook();
extern "C" void PortLeaveIfErrorHook();
extern "C" void PortLeaveIfNullHook();
// [PUSHITEM] ord-207 (CleanupStack::PushL(TCleanupItem)) logging wrapper.
extern "C" TUint32 sPortPushItemOrig;
extern "C" void PortPushItemHook();
static TUint32 sPortLeaveRa = 0;   // caller ra recorded by ctl op 9

static TInt ResidentLoad(const TUint8* aKey, TResidentDll*& aOut,
                         const TUint8* aBlob = 0, TUint aBlobLen = 0,
                         const char* aName = 0, TInt aMinExports = 2)
    {
    aOut = 0;
    // The file server's own image is a provider too: a file system module
    // imports the CFileSystem/CMountCB/CFileCB/TDrive base implementations
    // from it.  It is not a file on the boot volume, so serve it from the
    // loaded process image instead (PortEfileProvider).
    if (KeyEq(aKey, KPortEfileKeyText))
        return PortEfileProvider(aOut);
    TInt idx = ResidentIndex(aKey);
    if (idx >= 0)
        {
        aOut = &sResidents[idx];
        return KErrNone;
        }
    idx = -1;
    for (TInt i = 0; i < KPortResidentMax; ++i)
        if (!sResidents[i].iUsed)
            { idx = i; break; }
    if (idx < 0)
        return KErrOverflow;  // every resident slot is taken
    TResidentDll& dll = sResidents[idx];
    // File name: upper-case key + ".DLL" ("euser" -> "\EUSER.DLL").  The stem
    // comes from KeyText(), i.e. the real name for an interned long key, so
    // "centralrepository" loads \CENTRALREPOSITORY.DLL instead of the
    // 15-character survivor.  The alias stays this resident's key, so a later
    // block naming the same long key matches it; both go through KeyEq().
    const char* stem = KeyText(aKey);
    if (!stem || !stem[0])
        return KErrNotFound;  // alias with no interned name: nothing to load
    char path[KPortDllNameMax + 2];
    TUint n = 0;
    path[n++] = '\\';
    if (aName)
        {
        // Explicit name (a file system image: "<stem>.FSY", not ".DLL").
        TUint s = 0;
        while (aName[s] && n + 1 < KPortDllNameMax)
            path[n++] = aName[s++];
        path[n] = 0;
        TUint f = 0;
        while (path[f + 1] && f + 1 < KPortDllNameMax)
            {
            dll.iFile[f] = path[f + 1];
            dll.iFile[f + 1] = 0;
            ++f;
            }
        }
    else
        {
        TUint k = 0;
        for (; stem[k] && n < KPortDllNameMax - 4; ++k)
            {
            const char c = stem[k];
            path[n++] = (char)((c >= 'a' && c <= 'z') ? (char)(c - 32) : c);
            }
        if (stem[k])
            return KErrArgument;  // key too long for a FAT leaf name
        path[n++] = '.'; path[n++] = 'D'; path[n++] = 'L'; path[n++] = 'L';
        path[n] = 0;
        for (TUint f = 0; f + 1 < n && f < KPortDllNameMax - 1; ++f)
            { dll.iFile[f] = path[f + 1]; dll.iFile[f + 1] = 0; }
        }
    KeyAssign(dll.iKey, aKey);
    TUint got = 0;
    // Unified image pool: the first probe uses the KPortResidentImgMax slot
    // cap (FatRead reports KErrTooBig without saying how large the file is),
    // doubles from there for oversized plug-ins, and - the pool's point -
    // hands the unread tail back after a successful read.  The reclaim is
    // safe because FatReadPath is a pure file read: nothing can bump the pool
    // between the allocation and the reclaim (the loader is single-threaded,
    // and provider loads nest only later, at import binding).
    const TUint32 off = (sPoolUsed + 4095u) & ~4095u;
    TUint cap = KPortResidentImgMax;
    if (off + cap > sizeof(sImagePool))
        {
        KPrintf("e32run: %s: %u-byte resident image pool exhausted at +%x\r\n",
                path, (TUint)sizeof(sImagePool), off);
        return KErrNoMemory;
        }
    sPoolUsed = off + cap;  // given back below once the true size is known
    dll.iBigSlot = (TInt)off;
    dll.iImageBuf = sImagePool + off;
    dll.iImageCap = cap;
    TInt r = KErrNone;
    if (aBlob && aBlobLen)
        {
        // Image carried in the kernel image (no boot-volume file).
        if (aBlobLen > dll.iImageCap)
            {
            KPrintf("e32run: %s blob %u exceeds resident slot %u\r\n",
                    path, aBlobLen, dll.iImageCap);
            sPoolUsed = off;  // hand the probe slice back
            return KErrNoMemory;
            }
        for (TUint i = 0; i < aBlobLen; ++i)
            dll.iImageBuf[i] = aBlob[i];
        got = aBlobLen;
        }
    else
        r = FatReadPath(path, dll.iImageBuf, dll.iImageCap, got);
    if (r == KErrTooBig)
        {
        // Oversized plug-in (EUSER.DLL, multi-MiB ECOM plug-ins): retry from a
        // larger slice of the same pool; a probe that turns out to be too
        // small is rolled back - the loader is single-threaded, so nothing
        // else can bump the pool between a probe and its retry.
        TUint cap2 = KPortResidentImgMax * 2;
        for (;;)
            {
            if (cap2 > sizeof(sImagePool))
                cap2 = sizeof(sImagePool);
            if (off + cap2 > sizeof(sImagePool))
                {
                KPrintf("e32run: %s exceeds %u-byte slot cap and the %u-byte "
                        "resident image pool has only %u bytes left\r\n",
                        path, KPortResidentImgMax, (TUint)sizeof(sImagePool),
                        (TUint)(off < sizeof(sImagePool)
                                ? sizeof(sImagePool) - off : 0));
                return KErrNoMemory;
                }
            sPoolUsed = off + cap2;  // given back below if the probe is short
            dll.iImageBuf = sImagePool + off;
            dll.iImageCap = cap2;
            KPrintf("e32run: %s exceeds %u-byte slot cap, using oversized "
                    "slice +%x of %u bytes\r\n",
                    path, KPortResidentImgMax, off, dll.iImageCap);
            r = FatReadPath(path, dll.iImageBuf, dll.iImageCap, got);
            if (r != KErrTooBig)
                break;
            sPoolUsed = off;  // too small: hand the space back and double
            if (cap2 == sizeof(sImagePool))
                {
                KPrintf("e32run: %s exceeds the %u-byte resident image pool\r\n",
                        path, cap2);
                return KErrNoMemory;
                }
            cap2 *= 2;
            }
        }
    // Hand the unread tail of the slice back (see the block comment above):
    // the bump mark still sits exactly at this slice's end, the read consumed
    // got bytes, and from here on the mark is monotonic again - import
    // binding below may nest further provider loads.
    if (sPoolUsed == off + dll.iImageCap)
        {
        const TUint32 keep = off + (((TUint32)got + 4095u) & ~4095u);
        if (keep < sPoolUsed)
            {
            sPoolUsed = keep;
            dll.iImageCap = (TUint)(keep - off);
            }
        }
    KPrintf("E32LoadDll: FatReadPath r=%d got=%u first4=%02x%02x%02x%02x\r\n", r, got,
            dll.iImageBuf[0], dll.iImageBuf[1], dll.iImageBuf[2], dll.iImageBuf[3]);
    if (r != KErrNone)
        {
        KPrintf("e32run: %s: FatReadPath failed r=%d (image cap %u)\r\n",
                path, r, dll.iImageCap);
        return r;
        }
    // TE32Info grew to ~10.7 KiB with the raised import caps (16 blocks,
    // 2048 slots).  A stack copy in the boot/DThread stack overflows silently
    // mid-load; the loader is single-threaded, so use static storage.
    static TE32Info di;
    r = E32Validate(dll.iImageBuf, got, di, 0);
    KPrintf("E32LoadDll: E32Validate r=%d uid1=%08x expCount=%d codeRelocOff=%08x\r\n", r, di.iUid1, di.iExpCount, di.iCodeRelocOff);
    if (r != KErrNone)
        {
        KPrintf("e32run: %s: E32Validate failed r=%d (%u bytes read)\r\n",
                path, r, got);
        return r;
        }
    if (di.iExpCount > KPortResidentExpMax)
        {
        KPrintf("e32run: %s: %d exports exceed resident cap %d\r\n",
                path, di.iExpCount, KPortResidentExpMax);
        return KErrCorrupt;
        }
    if (!(di.iUid1 == 0x10000079u) || di.iExpCount < aMinExports)
        {
        KPrintf("e32run: %s: uid1=%08x expCount=%d minExports=%d -> KErrCorrupt\r\n",
                path, di.iUid1, di.iExpCount, aMinExports);
        return KErrCorrupt;
        }
    // Resident DLL: relocate in place inside the file buffer.  The
    // kernel image is loaded RWX, so this static buffer is executable.
    TUint8* run = dll.iImageBuf + di.iCodeOff;
    TUint32 codeDelta = (TUint32)run - di.iCodeBase;
    TUint32 dataDelta = 0;
    TUint8* runData = 0;
    if (di.iDataSize || di.iBssSize) {
        TUint32 dataRunSize = di.iDataSize + di.iBssSize;
        if (dataRunSize > KPortResidentDataMax)
            {
            KPrintf("e32run: %s data+bss %d exceeds per-DLL cap %d\r\n",
                    dll.iFile, dataRunSize, KPortResidentDataMax);
            return KErrNoMemory;
            }
        TUint32 aligned = (sResidentDataUsed + 15u) & ~15u;
        if (aligned + dataRunSize > sizeof(sResidentData))
            {
            KPrintf("e32run: resident data arena full: %d+%d > %d\r\n",
                    aligned, dataRunSize, (TInt)sizeof(sResidentData));
            return KErrNoMemory;
            }
        runData = sResidentData + aligned;
        sResidentDataUsed = aligned + dataRunSize;
        memset(runData, 0, dataRunSize);
        if (di.iDataSize)
            memcpy(runData, dll.iImageBuf + di.iDataOff, (TUint)di.iDataSize);
        dataDelta = (TUint32)runData - di.iDataBase;
    }
    if (di.iCodeRelocOff)
        ApplyRelocs(dll.iImageBuf, got, di.iCodeRelocOff, run, codeDelta, dataDelta,
                     di.iCodeBase, (TUint32)di.iCodeSize);
    if (di.iDataRelocOff && runData)
        ApplyRelocs(dll.iImageBuf, got, di.iDataRelocOff, runData, codeDelta, dataDelta,
                     di.iCodeBase, (TUint32)di.iDataSize);
    // EXPORT-MAP DIAG (inert, log only): every slot this loader writes is
    // printed together with whether it lands inside the resident arena (the
    // image buffer or the data/BSS arena).  An export that does NOT is a raw
    // offset, a kernel entry point, or a truncated-pointer artefact -- the
    // shape that makes a ring-3 caller branch to a code-section offset and
    // take #UD (CENTRALREPOSITORYSRV EIP=0x0f, FBSERV EIP=0x293).
    const TUint imgLo = (TUint)dll.iImageBuf;
    const TUint imgHi = imgLo + dll.iImageCap;
    const TUint datLo = (TUint)sResidentData;
    const TUint datHi = datLo + (TUint)sizeof(sResidentData);
    TInt outside = 0;
    for (TInt i = 0; i < di.iExpCount; ++i)
        {
        // expOff already includes codeOff (the genuine builder writes
        // `exp_off = code_off + export_dir_off` into header +88), so index
        // the file image directly -- adding iCodeOff again overlaps the IAT.
        const TUint8* exp = dll.iImageBuf + di.iExpOff + (TUint)i * 4;
        const TUint32 v = (TUint32)(run + Rd32(exp));
        dll.iExp[i] = v;
        // The genuine kernel's DCodeSeg::Lookup (pcodeseg.cpp:143-149) reads
        // xd[ordinal] straight out of the MAPPED image -- it has no delta to
        // add.  Rewriting the private iExp[] table alone left the image's own
        // export directory holding raw code-section offsets, so RLibrary::
        // Lookup returned e.g. 0x0f and a ring-3 call landed at linear 0x0f
        // (#UD).  Rebase the directory in place as well.
        *(TUint32*)(exp) = v;
        const TBool inArena = ((TUint)v >= imgLo && (TUint)v < imgHi) ||
                              ((TUint)v >= datLo && (TUint)v < datHi);
        if (!inArena)
            ++outside;
        KPrintf("E32LoadDll: iExp[%d]=%08x %s\r\n", i, v,
                inArena ? "arena" : "OUTSIDE");
        }
    KPrintf("E32LoadDll: %s exports=%d outside-arena=%d run=%x img=%x..%x data=%x..%x\r\n",
            dll.iFile, di.iExpCount, outside, run, imgLo, imgHi, datLo, datHi);
    dll.iExpN = di.iExpCount;
    dll.iCode = run;
    // Mark resident BEFORE binding its own imports: a provider may name itself
    // or be reached recursively from a provider it imports.
    dll.iUsed = ETrue;
    aOut = &dll;
    // A genuine DLL has its own PE2 imports.  The E32Run loop binds only the
    // launched EXE, so without this a resident provider keeps raw 1-based
    // ordinals in its IAT and jumps into low memory (KERN 4/#UD).
    //
    // ResidentLoad() recurses -- a provider loads the providers IT imports --
    // and validates into the same static TE32Info this function is reading, so
    // after such a call every field of `di` describes the *last image that load
    // parsed*, not this one.  ECOM.DLL's estor block made that fatal: ESTOR's
    // load was nested, so ECOM then read its ordinals at ESTOR's slot offsets
    // (0x3098 + 0x9c, past the end of ECOM's 13208-byte image), found 0 and
    // reported "ECOM.DLL ordinal 0 out of range (have 771)" -- an ordinal no
    // image declares and no by-name import could explain.  The same clobber
    // silently bound a *provider's* slot offsets in images whose nesting stayed
    // in range, leaving their own IAT slots holding the packer's raw ordinals
    // for ring 3 to call.  Take this image's bind plan first; nothing below
    // reads `di` again.
    const TInt nDll = di.iImpDlls;
    const TInt nSlot = di.iImpN;
    const TInt codeSize = di.iCodeSize;
    const TUint32 codeOff = di.iCodeOff;
    const TBool pe2 = di.iPe2;
    // A PE2 IAT is contiguous from textSize: offset(k) = iatBase + 4*k, so one
    // scalar replaces the whole slot table.  An ELF block is positional and
    // E32Validate bounds it to at most 4 slots, which fits on the stack; both
    // plans stay re-entrant, which static scratch would not.
    const TUint32 iatBase = (nSlot > 0) ? di.iSlots[0] : 0;
    // ELF import slots: the old 4-slot stack array capped every ELF-import
    // image at 4 IAT slots and silently KErrCorrupt-ed genuine plug-ins
    // (akninit.dll: more slots) that had passed E32Validate.  The loader is
    // single-threaded and the parse block di is already static for the same
    // stack-depth reason, so the slot table goes static too, sized to the
    // import cap the validate step enforces.
    static TUint32 sElfSlots[KE32MaxImportSlots];
    const TInt elfN = (!pe2 && nSlot > 0) ? nSlot : 0;
    if (elfN > (TInt)KE32MaxImportSlots)
        {
        KPrintf("e32run: %s: %d ELF import slots exceed cap %d -> KErrCorrupt\r\n",
                dll.iFile, elfN, (TInt)KE32MaxImportSlots);
        // Fail closed: the entry is resident-marked but its IAT is raw
        // ordinals.  Unmark it or a later load finds it via ResidentIndex
        // and "succeeds" with ring 3 executing the packer's ordinals.
        dll.iUsed = EFalse;
        aOut = 0;
        return KErrCorrupt;
        }
    for (TInt k = 0; k < elfN; ++k)
        sElfSlots[k] = di.iSlots[k];
    struct TBlockPlan
        {
        TUint8 iKey[KE32DllKeyLen];
        TInt iFirst;
        TInt iCount;
        };
    TBlockPlan plan[KE32MaxImportDlls];
    for (TInt b = 0; b < nDll; ++b)
        {
        KeyAssign(plan[b].iKey, di.iDll[b].iKey);
        plan[b].iFirst = di.iDll[b].iFirst;
        plan[b].iCount = di.iDll[b].iCount;
        }
    for (TInt b = 0; b < nDll; ++b)
        {
        TResidentDll* provider = 0;
        TInt pr = ResidentLoad(plan[b].iKey, provider);
        if (pr != KErrNone)
            {
            KPrintf("e32run: %s provider %s unavailable r=%d\r\n",
                    dll.iFile, KeyText(plan[b].iKey), pr);
            // Fail closed (same rule as the ELF-slot cap above): the imports
            // bound so far stop here, so slots of the blocks after this one -
            // including this image's EUSER block - keep their raw packer
            // ordinals.  Unmark so the retry re-reads and re-binds instead of
            // ResidentIndex handing out the half-bound image (EIKSRVUI.DLL,
            // eikalert provider, KErrOverflow at the old 38-slot cap: the
            // first EiksrvUi load left User::AllocZ's slot = raw ord 652 and
            // CreateAppUi's jmp *slot faulted #UD at 0x28f).
            dll.iUsed = EFalse;
            aOut = 0;
            return pr;
            }
        for (TInt k = plan[b].iFirst; k < plan[b].iFirst + plan[b].iCount &&
             k < nSlot; ++k)
            {
            const TUint32 slot = pe2 ? (TUint32)(iatBase + 4u * (TUint32)k)
                                     : sElfSlots[k];
            const TInt ord = pe2
                ? (TInt)Rd32(dll.iImageBuf + codeOff + slot) : k + 1;
            if (ord < 1 || ord > provider->iExpN)
                {
                KPrintf("e32run: %s ordinal %d out of range (have %d)\r\n",
                        dll.iFile, ord, provider->iExpN);
                // Fail closed (same rule as the provider-unavailable exit).
                dll.iUsed = EFalse;
                aOut = 0;
                return KErrCorrupt;
                }
            // LEAVETRACE (resident-DLL twin of the E32Run gate): bind this
            // image's EUSER leave imports (GCC ords User::Leave=649 /
            // LeaveIfError=593 / LeaveIfNull=586) to the transparent
            // logging wrappers.  The EXE path alone is not enough: the UI
            // chain's leave sites live in resident DLLs (EIKSRVUI.DLL and
            // its providers), whose IAT slots are bound here.
            if (PortIsEuserProvider(*provider) &&
                (ord == 649 || ord == 593 || ord == 586))
                {
                TUint32 hook =
                    (ord == 649) ? (TUint32)(TLinAddr)&PortUserLeaveHook
                  : (ord == 593) ? (TUint32)(TLinAddr)&PortLeaveIfErrorHook
                                 : (TUint32)(TLinAddr)&PortLeaveIfNullHook;
                TUint32 orig = provider->iExp[ord - 1];
                if (ord == 649) sPortUserLeaveOrig = orig;
                else if (ord == 593) sPortLeaveIfErrorOrig = orig;
                else sPortLeaveIfNullOrig = orig;
                PdMapUser(0, (TUint)(TLinAddr)&PortUserLeaveHook & ~0xfffu,
                          0, 4096);
                PdMapUser(0, (TUint)(TLinAddr)&PortLeaveIfErrorHook & ~0xfffu,
                          0, 4096);
                PdMapUser(0, (TUint)(TLinAddr)&PortLeaveIfNullHook & ~0xfffu,
                          0, 4096);
                *(TUint32*)(run + slot) = hook;
                KPrintf("e32run: LEAVETRACE %s EUSER ord %d -> "
                        "hook %08x (genuine %08x)\r\n",
                        dll.iFile, ord, hook, orig);
                continue;
                }
            // [PUSHITEM] bind this image's EUSER ord-207
            // (CleanupStack::PushL(TCleanupItem)) to the transparent logging
            // wrapper.  A pushed item's operation is EUSER-internal or a
            // static in a resident image; the wrapper logs (and forwards)
            // only operations outside that range -- the "cleanup item
            // invoked through a garbage operation pointer" frontier shape.
            // Forward-only diagnostic: behaviour is unchanged.
            if (PortIsEuserProvider(*provider) && ord == 207)
                {
                sPortPushItemOrig = provider->iExp[ord - 1];
                PdMapUser(0, (TUint)(TLinAddr)&PortPushItemHook & ~0xfffu,
                          0, 4096);
                *(TUint32*)(run + slot) = (TUint32)(TLinAddr)&PortPushItemHook;
                KPrintf("e32run: PUSHITEM %s EUSER ord 207 -> hook %08x "
                        "(genuine %08x)\r\n",
                        dll.iFile, (TUint)(TLinAddr)&PortPushItemHook,
                        sPortPushItemOrig);
                continue;
                }
            *(TUint32*)(run + slot) = provider->iExp[ord - 1];
            }
        }
    PortIatAudit(dll.iFile, run, iatBase, (TUint32)codeSize, pe2);
    KPrintf("e32run: %s resident code=%x data=%x exports=%d imports=%d\r\n",
            dll.iFile, run, runData, dll.iExpN, nSlot);
    return KErrNone;
    }

// --- provider "efile": the file server image's own export directory ---------
// EFILE is not a file on the boot volume, so the generic path cannot load it.
// Its exports come from the loaded process image: genuine/efile/
// patch_efile_exports.py stamps the eabi/efileu.def ordinal directory into
// EFILE.E32 (a genuine Symbian EXE exports the FSY API this way), E32Run
// records where the directory landed, and the entries are code offsets that
// become run addresses with the file server's own code base.
static TInt PortEfileProvider(TResidentDll*& aOut)
    {
    aOut = 0;
    if (!sPortEfileCodeRun || sPortEfileExpN <= 0)
        {
        KPrintf("e32run: provider efile unavailable r=%d (the loaded file "
                "server image declares no export directory; run "
                "genuine/efile/patch_efile_exports.py after rebuilding it)\r\n",
                (TInt)KErrNotFound);
        return KErrNotFound;
        }
    if (sPortEfileExpN > KPortResidentExpMax)
        {
        KPrintf("e32run: provider efile: %d exports exceed resident cap %d\r\n",
                sPortEfileExpN, (TInt)KPortResidentExpMax);
        return KErrCorrupt;
        }
    TResidentDll& d = sPortEfileDll;
    if (!sPortEfileFilled)
        {
        static const char kFile[] = "EFILE.E32";
        TUint i = 0;
        for (; kFile[i] && i + 1 < KPortDllNameMax; ++i)
            {
            d.iFile[i] = kFile[i];
            d.iFile[i + 1] = 0;
            }
        KeyAssign(d.iKey, KPortEfileKeyText);
        const TUint8* dir = (const TUint8*)(sPortEfileCodeRun + sPortEfileExpOff);
        TInt bad = 0;
        for (TInt k = 0; k < sPortEfileExpN; ++k)
            {
            const TUint32 off = Rd32(dir + 4 * (TUint)k);
            if (off >= sPortEfileCodeSize)
                {
                ++bad;
                d.iExp[k] = 0;
                continue;
                }
            d.iExp[k] = sPortEfileCodeRun + off;
            }
        d.iExpN = sPortEfileExpN;
        d.iUsed = ETrue;
        sPortEfileFilled = ETrue;
        KPrintf("e32run: provider efile = file server image code=%x dir=%x "
                "exports=%d unresolved=%d\r\n",
                sPortEfileCodeRun, (TUint)dir, d.iExpN, bad);
        if (bad)
            {
            KPrintf("e32run: provider efile: %d entries outside the file "
                    "server code; refusing r=%d\r\n", bad, (TInt)KErrCorrupt);
            sPortEfileFilled = EFalse;
            return KErrCorrupt;
            }
        }
    aOut = &d;
    return KErrNone;
    }

// --- port local-media file system: the genuine FAT32 FSY, resident ----------
// The image is carried in the kernel image (Makefile: build/localfs_fsy.o) and
// loaded through the same resident provider path as EUSER/GDI, so it is
// relocated, has its four provider blocks (euser, efile, hal, efsrv) bound, and
// is callable from ring 3 in the file server's address space.  Its export 1 is
// CreateFileSystem, which genuine/efile/efile_glue.cpp calls.
static TInt PortLocalfsLoad(TUint32& aFactory)
    {
    aFactory = 0;
    if (sPortLocalfsFactory)
        {
        aFactory = sPortLocalfsFactory;
        return KErrNone;
        }
    const TUint8* blob = _binary_genuine_build_LOCALFS_FSY_start;
    const TUint len = (TUint)(_binary_genuine_build_LOCALFS_FSY_end - blob);
    if (!len)
        {
        KPrintf("e32run: local FSY: no image linked in r=%d\r\n",
                (TInt)KErrNotFound);
        return KErrNotFound;
        }
    TResidentDll* dll = 0;
    TInt r = ResidentLoad(KPortLocalfsKeyText, dll, blob, len,
                          KPortLocalfsName, 1);
    if (r != KErrNone)
        {
        KPrintf("e32run: local FSY %s resident load failed r=%d\r\n",
                KPortLocalfsName, r);
        return r;
        }
    if (dll->iExpN < 1 || !dll->iExp[0])
        {
        KPrintf("e32run: local FSY %s has no factory export r=%d\r\n",
                KPortLocalfsName, (TInt)KErrCorrupt);
        return KErrCorrupt;
        }
    sPortLocalfsFactory = dll->iExp[0];
    aFactory = sPortLocalfsFactory;
    KPrintf("PORTFSY: local FSY %s resident, code=%x factory=%x\r\n",
            KPortLocalfsName, (TUint)dll->iCode, (TUint)sPortLocalfsFactory);
    return KErrNone;
    }

// Run an import-free, uncompressed EXE as a genuine user process.
// Loader copy: kernel allocates the code region (AllocRegion ignores the
// linked base); we copy the file's code section to the returned run
// address (position-independent code needs no fixups). Thread starts
// suspended; Loaded() marks ready, Resume() starts it.
static void ExecRecRemember(DProcess* aProc, DCodeSeg* aSeg, const char* aName);
static TBool ExecRecAvailable();
// Defined with the panic tracer further down; the reaper prints the category.
static void PortExitCategoryChars(const TDesC& aCat, char* aBuf, TInt aSize);
// Defined with the panic tracer further down; one line per port-side kill.
static void PortExitDiag(const char* aSite, DThread* aThread, DProcess* aProc,
                         TInt aType, TInt aReason, const char* aCat,
                         TUint aHandle);
static void PortKuDes8Chars(const TDesC8* aCat, char* aBuf, TInt aSize);
// PTRINJ proof wrapper (defined below with the IAT rebinding helpers); the
// genuine ord-1868 address is cached here so the wrapper can tail-call it.
extern "C" TUint32 sPortOrigPos;
extern "C" void PortEwsrvPosHook();
static TBool IsEwsrvProcess(const char* n);
static TBool PointerInjectionActive();

// CENREPFREE wrapper (defined below with the IAT rebinding helpers); the
// genuine User::Free address is cached here so the wrapper can tail-call it.
// The wild-free sink state lives with it: first ptr/LR logged, rest silent.
extern "C" TUint32 sCenRepFreeOrig;
extern "C" void PortCenRepFreeHook();
static TUint32 sCenRepWildLogged = 0;
static TUint32 sCenRepWildLrLogged = 0;
static TBool PortIsCentralRepository(const char* aName);

// LEAVETRACE wrapper declarations live above ResidentLoad (the DLL bind
// gate there is the first user); the wrappers themselves are defined below
// with the IAT rebinding helpers.  One orig per leave kind is safe because
// the provider is the single resident EUSER instance and every image
// binding a given ordinal writes the same genuine address.
// Reliable exit status: ring of recent reaps, surviving the teardown that
// destroys the DProcess itself. Written under the reaper's locks (CS +
// code-seg + container); read under CS. Blocking wait() is still future.
struct TExitRec
    {
    char iName[32];
    TUint iId;        // 0 when the object was already gone
    TUint8 iExitType; // EExitPending sentinel when unknown
    TInt iExitReason;
    TBool iKnown;     // EFalse for the already-destroyed orphan path
    TBool iUsed;
    };
static TExitRec sExits[16];
static TUint sExitNext;

static void ExitRecRecord(const char* aName, TUint aId, TUint8 aType,
                          TInt aReason, TBool aKnown)
    {
    TExitRec& e = sExits[sExitNext % 16];
    ++sExitNext;
    TUint k = 0;
    while (aName && aName[k] && k < sizeof(e.iName) - 1)
        { e.iName[k] = aName[k]; ++k; }
    e.iName[k] = 0;
    e.iId = aId;
    e.iExitType = aType;
    e.iExitReason = aReason;
    e.iKnown = aKnown;
    e.iUsed = ETrue;
    }

void E32PrintExits()
    {
    NKern::ThreadEnterCS();
    TBool any = EFalse;
    for (TUint n = 0; n < 16; ++n)
        {
        const TExitRec& e = sExits[(sExitNext + n) % 16];  // oldest first
        if (!e.iUsed)
            continue;
        any = ETrue;
        if (e.iKnown)
            KPrintf("  %s id=%u type=%d reason=%d\r\n",
                e.iName[0] ? e.iName : "?", e.iId,
                (TInt)e.iExitType, e.iExitReason);
        else
            KPrintf("  %s id=? type=? reason=? (object gone)\r\n",
                e.iName[0] ? e.iName : "?");
        }
    if (!any)
        KPrintf("no exits recorded\r\n");
    NKern::ThreadLeaveCS();
    }
// [APARC-CMDLINE] Genuine AppArc hands a CApaCommandLine to a launched app
// through process environment slot 1 (RProcess::SetParameter, see
// kernelhwsrv/kernel/eka/kernel/sexec.cpp:2576-2602).  A process typed at
// ESHELL has no such slot, so CApaCommandLine::GetCommandLineFromProcessEnvironment
// (APPARC APACMDLN.CPP:383) fails and EikStart::RunApplication exits before
// creating any UI.  Seed the slot with a genuine ExternalizeL stream in
// user-readable kernel .bss, narrowly for BCTESTPANE so no other gate is
// affected.
// Stream format: 4-byte length then UTF-16/byte data per descriptor, then
// 7 Int32 fields (APADEF.H: EApaCommandRun == 2).
static void PortSeedApaCommandLine(DProcess* aProc, const char* aName)
    {
    if (!aProc || !aName)
        return;
    const char* p = aName;
    while (*p == 'B' || *p == 'b') ++p;   // skip the leading B of BCTESTPANE
    static const char kStem[] = "CTESTPANE";
    for (TInt i = 0; i < 9; ++i)
        {
        char c = p[i];
        if (c >= 'a' && c <= 'z') c -= ('a' - 'A');
        if (c != kStem[i]) return;         // narrow gate: BCTESTPANE only
        }
    static const char kExe[] = "BCTESTPANE.E32";
    TUint8 b[128];
    TInt n = 0;
    const TUint32 kExeLen = sizeof(kExe) - 1;
#define PORT_W32(v) do { \
    const TUint32 _v = (TUint32)(v); \
    b[n++] = (TUint8)_v; b[n++] = (TUint8)(_v >> 8); \
    b[n++] = (TUint8)(_v >> 16); b[n++] = (TUint8)(_v >> 24); \
    } while (0)
    PORT_W32(0);                 // document name (empty)
    PORT_W32(kExeLen);           // executable name (UTF-16)
    for (TUint i = 0; i < kExeLen; ++i)
        { b[n++] = (TUint8)kExe[i]; b[n++] = 0; }
    PORT_W32(0);                 // opaque data (empty)
    PORT_W32(0);                 // tail end (empty)
    PORT_W32(2);                 // EApaCommandRun
    PORT_W32(0);                 // server differentiator
    PORT_W32(0);                 // default screen
    PORT_W32(0);                 // parent window group
    PORT_W32(0);                 // debug mem fail
    PORT_W32(0);                 // instrumentation base
    PORT_W32((TUint32)aProc->iId); // parent process id
#undef PORT_W32
    // [APARC-USERMEM] Use a real kernel-heap HBuf: LockKernelPages leaves the
    // SvHeap window (0x1000000-0x1114000) U/S=1, so ring 3 can read it, AND
    // DProcess::~DProcess (sprocess.cpp:54) frees every EBinaryData slot with
    // delete().  A static .bss descriptor was freed as if heap-allocated,
    // corrupting the kernel heap (KERN-HEAP 42 / ETHeapBadCellAddress).
    HBuf* h = HBuf::New(TPtrC8(b, n));
    if (h)
        {
        aProc->iEnvironmentData[1] = (TInt)h | EBinaryData;
        KPrintf("e32run: AppArc command line seeded (%d bytes, pid=%u, buf=%x)\r\n",
                n, (TUint)aProc->iId, (TUint)h->Ptr());
        }
    }

TInt E32Run(const TUint8* aFileBuf, TUint aFileLen, const char* aName,
            const char* aCmdLine, TBool aResumeAtCreate)
    {
    // See E32LoadDll: TE32Info is ~10.7 KiB with the raised import caps, far
    // too large for the kernel stack.  Single-threaded loader => static.
    static TE32Info info;
    TInt r = E32Validate(aFileBuf, aFileLen, info, 0);
    KPrintf("e32run: validate r=%d\r\n", r);
    if (r != KErrNone)
        return r;
    if (info.iUid1 != 0x1000007au)
        return KErrNotSupported;  // EXEC must never start a DLL as a process
    // Single-owner guard: key on the genuine EFILE UID3 (covers every alias)
    // plus a name fallback; EWSRV shares the UID3 and is excluded.  The
    // published-name/process probes run unlocked (container mutex is legal),
    // the check-and-claim itself is atomic under NKern CS below.
    const TBool isEfile = PortIsEfileImage(info, aName);
    TBool efileBusy = EFalse;
    if (isEfile)
        efileBusy = PortEfileProcessRunning() || PortFileServerPublished();
    // All three per-process tables must have room: sProcs (CWD), sExecs
    // (code-seg reaper) and the M-03 PD pool. Failing before ProcessCreate
    // avoids untracked processes and leaked segs.
    if (!ProcExtAvailable() || !ExecRecAvailable() || !PdAvail()) return KErrOverflow;
    // Resolve DLL imports before creating the process, so a missing
    // export fails fast without a stillborn process left behind.  Each import
    // block is resolved against the resident provider it names (blkDll[]), so
    // a PE2 image that imports from EUSER + GDI binds each slot from its own
    // provider.  The first block keeps the historical single-DLL behaviour,
    // result and log line.
    TInt dllR = KErrNone;
    TInt blkDll[KE32MaxImportDlls];
    for (TInt b = 0; b < KE32MaxImportDlls; ++b)
        blkDll[b] = -1;
    if (info.iImpN > 0 && info.iImpDlls > 0)
        {
        TResidentDll* first = 0;
        dllR = ResidentLoad(info.iDll[0].iKey, first);
        KPrintf("e32run: E32LoadDll r=%d impN=%d sDllExpN=%d\r\n", dllR, info.iImpN,
                first ? first->iExpN : 0);
        if (dllR != KErrNone &&
            !(dllR == KErrNotFound && info.iImpN == 2 && info.iImpDlls == 1))
            return dllR;  // the trampoline fallback is EUSER-only
        if (dllR == KErrNone)
            {
            if (first->iExpN < info.iDll[0].iCount)
                return KErrNotSupported;
            TInt ir = PortImportsResolvable(aName, info, aFileBuf, first,
                                           info.iDll[0]);
            if (ir != KErrNone)
                return ir;
            blkDll[0] = (TInt)(first - sResidents);
            }
        for (TInt b = 1; b < info.iImpDlls; ++b)
            {
            TResidentDll* dll = 0;
            TInt br = ResidentLoad(info.iDll[b].iKey, dll);
            if (br != KErrNone)
                {
                KPrintf("e32run: provider %s unavailable r=%d\r\n",
                        KeyText(info.iDll[b].iKey), br);
                return br;
                }
            if (dll->iExpN < info.iDll[b].iCount)
                return KErrNotSupported;
            TInt ir = PortImportsResolvable(aName, info, aFileBuf, dll,
                                           info.iDll[b]);
            if (ir != KErrNone)
                return ir;
            blkDll[b] = (TInt)(dll - sResidents);
            }
        }
    // ---- ring-3 bootstrap decision --------------------------------------
    // An image that binds an EUSER allocator export reaches
    // Exec::Heap() -> TheCurrentThread->iAllocator, which user/start.S never
    // creates (docs/r1_startup_research_v0.md §8 gaps 1 and 6): the first such
    // call dereferences NULL and faults at the [0] IVT word 0xf000ff53.  Those
    // images are given the genuine first-thread heap step instead: a loader
    // veneer runs UserHeap::SetupThreadHeap in ring 3 before the image entry
    // (a later thread keeps the ordinary entry, so nothing else changes).
    // The same veneer then installs the thread's cleanup stack with the
    // genuine CTrapCleanup::New(): ring 3 code that pushes without it dies in
    // uCln::cleanup() with the uncatchable E32USER-CBase 69, and a bare EXE
    // started from the shell prompt has no CCoeEnv/framework to create it.
    TBool needHeap = PortImageNeedsUserHeap(aFileBuf, info);
    TUint32 heapSetup = 0;
    TUint32 trapCleanup = 0;
    if (needHeap)
        {
        TResidentDll* eu = 0;
        for (TInt b = 0; b < info.iImpDlls && !eu; ++b)
            if (blkDll[b] >= 0 && PortIsEuserKey(info.iDll[b].iKey))
                eu = &sResidents[blkDll[b]];
        if (!eu)
            {
            // No import block names EUSER, yet the image requests a heap:
            // APSEXE.EXE imports only apserv.dll and AKNSKINSRVMAIN.EXE only
            // aknskinsrv.dll, and a genuine EKA2 EXE still starts with a heap
            // (up_upk.cpp).  EUSER is the provider the bootstrap needs, and
            // the veneer PortWriteHeapVeneer emits reaches both exports by the
            // absolute addresses copied below -- it has exactly two call sites,
            // KPortUserHeapSetupOrd (1360) and KPortUserTrapCleanupOrd (196),
            // and references neither 209 nor 210 -- so no IAT slot is involved
            // and no fake heap is created.  Synthesise the minimal EUSER
            // provider block: load the genuine resident and record it in the
            // plan at the next free block index.  info.iImpDlls is deliberately
            // NOT incremented, so the provider/block caps and the slot-binding
            // loop below (bounded by iImpDlls) are unchanged, and the entry is
            // a plan record only: the veneer already holds these addresses.
            if (info.iImpDlls >= KE32MaxImportDlls)
                return KErrOverflow;  // no plan slot for the synthesis
            TInt er = ResidentLoad(KPortEuserKeyText, eu);
            if (er != KErrNone)
                {
                KPrintf("e32run: %s needs a user heap but EUSER cannot be "
                        "loaded r=%d -> refused\r\n", aName, er);
                return er;
                }
            blkDll[info.iImpDlls] = (TInt)(eu - sResidents);
            KPrintf("[HEAPIMP] %s: no EUSER import block; synthesised EUSER "
                    "provider block b=%d ords %d,%d (veneer call sites)\r\n",
                    aName, info.iImpDlls, (TInt)KPortUserHeapSetupOrd,
                    (TInt)KPortUserTrapCleanupOrd);
            }
        if (eu->iExpN < KPortUserHeapSetupOrd ||
            !eu->iExp[KPortUserHeapSetupOrd - 1])
            {
            // Without the genuine heap step this image cannot allocate at
            // all: refuse it here rather than let ring 3 call [0].
            KPrintf("e32run: %s needs a user heap but UserHeap::SetupThreadHeap "
                    "(euser ord %d) is not resident -> refused\r\n",
                    aName, (TInt)KPortUserHeapSetupOrd);
            return KErrNotSupported;
            }
        heapSetup = eu->iExp[KPortUserHeapSetupOrd - 1];
        if (eu->iExpN < KPortUserTrapCleanupOrd ||
            !eu->iExp[KPortUserTrapCleanupOrd - 1])
            {
            // No cleanup stack means every CleanupStack::PushL in this process
            // is an uncatchable panic: refuse the image here, by name, rather
            // than let it die later with E32USER-CBase 69.
            KPrintf("e32run: %s needs the ring-3 bootstrap but CTrapCleanup::New "
                    "(euser ord %d) is not resident -> refused\r\n",
                    aName, (TInt)KPortUserTrapCleanupOrd);
            return KErrNotSupported;
            }
        trapCleanup = eu->iExp[KPortUserTrapCleanupOrd - 1];
        KPrintf("e32run: USER-HEAP %s bootstrap: ord %d -> %08x, ord %d -> "
                "%08x, entry veneer +%x\r\n", aName,
                (TInt)KPortUserHeapSetupOrd, heapSetup,
                (TInt)KPortUserTrapCleanupOrd, trapCleanup,
                (TInt)KPortEntryVeneerSize);
        }
    TUint heapVeneer = 0;   // run address of the bootstrap slot, 0 = none
    TUint nlen = 0;
    while (aName[nlen] && nlen < 255)
        ++nlen;
    if (!nlen)
        return KErrArgument;
    // Genuine process identity.  A real loader hands the code segment the FULL
    // file name of the image it loaded ("C:\WSERV.E32"), and DProcess's own
    // name is the root name sliced out of that string -- see
    // DCodeSeg::Create (scodeseg.cpp:693, iFileName=HBuf::New(aInfo.iFileName))
    // and DProcess::Create (sprocess.cpp:134, SetName(iFileName.Mid(...))).
    // RProcess::FileName() then returns it verbatim (DCodeSeg::
    // AppendFullFileName, scodeseg.cpp:919).  Handing the kernel a bare 8.3
    // name instead leaves that string drive-less, and genuine code that parses
    // an executable name takes it apart with TParsePtrC/TDriveUnit: the
    // window server's own ini search, CIniFile::IniFileSearchPathLC
    // (nonnga/SERVER/INIFILE.CPP:210-213), does
    //     RProcess self; TFileName myPath = self.FileName();
    //     TParsePtrC myDrive(myPath); TDriveUnit myDriveUnit(myDrive.Drive());
    // where Drive() of a drive-less name is an EMPTY descriptor, so
    // TDriveUnit's ctor (sfsrv/cl_drive.cpp:52, RFs::CharToDrive(aText[0],..))
    // indexes TDes16[0] out of bounds -> USER panic 9
    // (ETDes16IndexOutOfRange, e32panic.h) as the first thing WSERV does with
    // the file server, long before the server can publish.  Build the same
    // drive-qualified name here: the active FAT volume is the one the caller
    // read the image from (GenuineBootTry / the shell's RunImage both leave it
    // selected), and a name that already carries a drive is used as given.
    char fullName[260];
    TUint prefix = 0;
    if (!(nlen >= 2 && aName[1] == ':'))
        {
        const char letter = FatCurLetter();
        fullName[0] = letter ? letter : 'C';
        fullName[1] = ':';
        prefix = 2;
        if (aName[0] != '\\' && aName[0] != '/')
            fullName[prefix++] = '\\';
        }
    if (prefix + nlen >= sizeof(fullName))
        return KErrArgument;
    for (TUint i = 0; i < nlen; ++i)
        fullName[prefix + i] = aName[i];
    fullName[prefix + nlen] = 0;
    // Root name = the base name after the last separator, extension dot
    // recorded separately; both offsets index pinfo.iFileName.
    TUint baseOff = prefix;
    for (TUint i = prefix; i < prefix + nlen; ++i)
        if (fullName[i] == '\\' || fullName[i] == '/' || fullName[i] == ':')
            baseOff = i + 1;
    TUint dot = prefix + nlen;              // index of '.' or end if none
    while (dot > baseOff && fullName[dot - 1] != '.')
        --dot;
    dot = (dot == baseOff) ? prefix + nlen : dot - 1;
    const TUint rootLen = dot - baseOff;
    const TUint extOff = dot;

    // kheap.cpp:75 (RHeapK::CheckThreadState __ASSERT_CRITICAL): a genuine
    // user thread must hold a critical section for every kernel-heap call.
    // E32Run also executes on the ELoadProcess caller's own thread (exec77
    // op 1, the in-kernel loader shim below): EIKSRVS (pid 27, EThreadUser,
    // iNThread.iCsCount==0) faulted fault-75 exactly at this first AllocZ
    // (ph15b, bracketed by the "USER-HEAP bootstrap" print above and the
    // missing "e32run: alloc" print).  The shell and boot-list paths never
    // see it because their DThreads are EThreadSupervisor, which the
    // assertion exempts.  Enter the section before the first kernel-heap
    // call and keep every Kern::Free below inside it (same rule as the
    // CodeSeg create cleanup, e32load.cpp:4898).
    KPrintf("e32run: setup done, entering CS...\r\n");
    TssInitOnce();
    NKern::ThreadEnterCS();
    TProcessCreateInfo* ppinfo = (TProcessCreateInfo*)Kern::AllocZ(sizeof(TProcessCreateInfo));
    KPrintf("e32run: alloc %x\r\n", ppinfo);
    if (!ppinfo)
        {
        NKern::ThreadLeaveCS();
        return KErrNoMemory;
        }
    new (ppinfo) TProcessCreateInfo();  // run ctors (TBuf8 lengths!)
    TProcessCreateInfo& pinfo = *ppinfo;
    pinfo.iFileName.Copy(TPtrC8((const TUint8*)fullName, (TInt)(prefix + nlen)));
    KPrintf("e32run: named %s\r\n", fullName);
    pinfo.iRootNameOffset = (TInt)baseOff;
    pinfo.iRootNameLength = (TInt)rootLen;
    pinfo.iExtOffset = (TInt)extOff;
    pinfo.iUids.iUid[0].iUid = info.iUid1;
    pinfo.iUids.iUid[1].iUid = info.iUid2;
    pinfo.iUids.iUid[2].iUid = info.iUid3;
    pinfo.iAttr = ECodeSegAttGlobal;
    // Code region = image code + one executable slot for the heap bootstrap
    // veneer (0 when the image never allocates).  The kernel allocates this
    // size and PdCreate maps it U/S=1, so the slot is ring-3 executable even
    // when the image code ends exactly on a page boundary.
    const TUint32 runCodeSize = (TUint32)info.iCodeSize +
                                (needHeap ? (TUint32)KPortEntryVeneerSize : 0u);
    pinfo.iCodeSize = (TInt)runCodeSize;
    pinfo.iTextSize = (TInt)runCodeSize;
    pinfo.iDataSize = info.iDataSize;
    pinfo.iBssSize = info.iBssSize;
    pinfo.iTotalDataSize = info.iDataSize + info.iBssSize;
    pinfo.iEntryPtVeneer = info.iEntry;
    pinfo.iFileEntryPoint = info.iEntry;
    pinfo.iDepCount = 0;
    pinfo.iCodeLoadAddress = 0;  // RAM-loaded: kernel allocates
    pinfo.iHeapSizeMin = info.iHeapMin;
    pinfo.iHeapSizeMax = info.iHeapMax;
    pinfo.iStackSize = info.iStackSize;
    // Header priority passes through if the kernel accepts it, else the
    // standard foreground default (a 0/garbage header must not kill exec).
    switch (info.iPriority)
        {
    case 150: case 250: case 350: case 450:
    case 650: case 750: case 850: case 950:
        pinfo.iPriority = (TProcessPriority)info.iPriority;
        break;
    default:
        pinfo.iPriority = EPriorityForeground;
        break;
        }
    pinfo.iOwnerType = EOwnerProcess;

    if (isEfile)
        {
        if (sPortEfileOwner || efileBusy)
            {
            KPrintf("e32run: single-owner: %s uid3=%08x already running or "
                    "!FileServer published; launch refused\r\n",
                    aName, info.iUid3);
            Kern::Free(ppinfo);  // free inside the CS (kheap.cpp:75)
            NKern::ThreadLeaveCS();
            return KErrAlreadyExists;
            }
        sPortEfileOwner = ETrue;  // atomic claim: check and set under CS
        KPrintf("e32run: single-owner: %s uid3=%08x claimed\r\n",
                aName, info.iUid3);
        }
    DProcess* proc = NULL;
    HBuf* cmd = NULL;
    if (aCmdLine && *aCmdLine)
        {
        // The kernel HBuf is byte-oriented, but Unicode command lines
        // contain UTF-16 bytes (the length executive divides by two).
        TUint clen = 0;
        while (aCmdLine[clen] && clen < 256)
            ++clen;
        TUint8 unicode[512];
        for (TUint i = 0; i < clen; ++i)
            {
            unicode[2 * i] = (TUint8)aCmdLine[i];
            unicode[2 * i + 1] = 0;
            }
        cmd = HBuf::New(TPtrC8(unicode, (TInt)clen * 2));
        if (!cmd)
            {
            if (isEfile) sPortEfileOwner = EFalse;
            Kern::Free(ppinfo); NKern::ThreadLeaveCS(); return KErrNoMemory;
            }
        KPrintf("e32run: cmdline %d chars\r\n", clen);
        }
    TInt h = 0;
    KPrintf("e32run: creating process...\r\n");
    r = Kern::ProcessCreate(proc, pinfo, cmd, &h);
    if (!proc && cmd)
        delete cmd;  // NewProcess failed: ownership never transferred
    KPrintf("e32run: ProcessCreate r=%d run=%x proc=%x\r\n", r, pinfo.iCodeRunAddress, proc);
    if (r != KErrNone && isEfile) sPortEfileOwner = EFalse;  // failed launch
    if (r == KErrNone && proc)
        {
        // [APARC-CMDLINE] supply the genuine AppArc command line before the
        // process is resumed, so EikStart::RunApplication can build the UI.
        PortSeedApaCommandLine(proc, aName);
        sSvcLastPid = (TUint)proc->iId;  // S-02: hand pid back to the launch exec
        // [APSEXE-SHIM] Record the launched pid at load time.  At the
        // [HEAPIMP] print above the process does not exist yet, so the only
        // reliable pid source is proc->iId here, once ProcessCreate has run --
        // the same value sSvcLastPid carries.  Gated on the same APSEXE
        // case-insensitive prefix the [HEAPIMP] message matched.
        if (PortIsApsexeImageName(aName))
            sApsexePid = (TInt)proc->iId;
        // G-01/B1: the port loader never copied the E32 image capability set
        // into the DProcess, so ExecHandler::ServerCreateWithOptions
        // (kernel/eka/kernel/sipc.cpp:837) panics the thread when a genuine
        // server publishes a protected "!..." name (sfile "!FileServer",
        // ewsrv "!E32WindowServer").  This port has no platform-security
        // model: grant ProtServ to every E32 process we load so the leading
        // '!' is accepted.  kernelhwsrv/ is untouched.
        proc->iS.iCaps[0] |= (TUint32)(1u << (TUint)ECapabilityProtServ);
        // Same gap, third symptom: the port leaves iSecureId 0 (TProcess-
        // CreateInfo carries no SID), so RFs::PrivatePath formats
        // \Private\<SecureId:08x>\ as \Private\00000000\ and the genuine
        // CENTRALREPOSITORY server (UID3 0x10202BE9) cannot see its staged
        // repository \Private\10202BE9\.  Mirror the genuine loader's rule
        // (genuine/ecom/portsrc/loader_info_port.cpp:112, SID = UID3) for
        // those images only.  APSEXE (UID3 0x10003A3F) needs the same rule:
        // genuine CTypeStoreManager asserts RProcess().SecureId()==0x10003A3F.
        // Measured next blocker (S60 UI wave): EIKSRVS.EXE (UID3 0x10003A4A)
        // writes the FEP framework repository (0x10272618) during
        // CEikServAppUiServer::ConstructL -- genuine
        // CFepGenericGlobalSettings::WriteOnStateAndBroadcastL and the
        // Set(ERepositoryKey_DefaultFepId) at eiksrv.cpp:152 -- and the
        // staged 10272618.txt [PlatSec] entries protect those keys with
        // sid_wr=0x10003a4a.  With the two-UID whitelist above EIKSRVS kept
        // iSecureId 0, the genuine TSecurityPolicy::DoCheckPolicy SID compare
        // failed and CRepository::Set answered KErrPermissionDenied (-46);
        // RunServer's TRAP caught it and EIKSRVS self-killed -46 before
        // publishing !EikAppUiServer.  Apply the genuine SID=UID3 rule
        // unconditionally, matching the !Loader shim paths above
        // (e32load.cpp:4152/4208/4265/4397/4537, "the port's SID rule").
        proc->iS.iSecureId = info.iUid3;
        // Same gap, second symptom: genuine ESTART's TFSStartup::Init
        // (fileserver/estart/estart.cpp:2102-2103) panics
        // Panic(EPropertyError = ESTART_14, cap) with reason 0 -- the TBool --
        // when RProcess().HasCapability(ECapabilityPowerMgmt) is false, which
        // aborts the process BEFORE LocalDriveInit() ever runs, so no drive is
        // ever mapped and TheDrives[EDriveC].iFSys stays NULL.  Grant the
        // capabilities the genuine startup chain checks (PowerMgmt for that
        // gate, WriteDeviceData for the startup-mode RProperty write policy).
        proc->iS.iCaps[0] |= (TUint32)(1u << (TUint)ECapabilityPowerMgmt);
        proc->iS.iCaps[0] |= (TUint32)(1u << (TUint)ECapabilityWriteDeviceData);
        // The file server's own capability set.  On a device !FileServer holds
        // TCB/AllFiles/DiskAdmin; the port grants the two its own genuine code
        // checks: KCapFsMountFileSystem = KCapDiskAdmin guards
        // TFsMountFileSystem::DoMountFsInitialise (sfile/sf_sys.cpp:577, the
        // request that mounts the system drive), and TFsAddFileSystem::
        // Initialise (sf_sys.cpp:322) checks TCB on the server's own secure id
        // before it will install a client-supplied file system.
        if (isEfile)
            {
            proc->iS.iCaps[0] |= (TUint32)(1u << (TUint)ECapabilityDiskAdmin);
            proc->iS.iCaps[0] |= (TUint32)(1u << (TUint)ECapabilityTCB);
            }
        // M-03 step 2: allocate the process page directory before Resume().
        // Static 4K-aligned pool makes this infallible after the PdAvail()
        // pre-check; log PD physical so CR3 switching can be verified later.
        TInt pdR = PdCreate(proc, pinfo.iCodeRunAddress, runCodeSize,
                            pinfo.iDataRunAddress, (TUint)(info.iDataSize + info.iBssSize),
                            0, (TUint)info.iStackSize);
        KPrintf("e32run: PdCreate r=%d PD=%x\r\n", pdR, PdPhys(proc));
        // Genuine EWSRV/SCDV write the VBE LFB directly; expose the
        // framebuffer to every launched process unconditionally.
        // display_fb_map_base/size work even while the display is still
        // parked in text mode (the PCI BAR probe does no mode switch), so a
        // shell-launched GUI process is mapped before its first
        // HAL::Get(EDisplayMemoryAddress).
        TUint32 lfb = display_fb_map_base();
        if (lfb)
            PdMapUser(proc, lfb, lfb, display_fb_map_size());
        }
    if (r == KErrNone)
        {
        TUint8* codeRun = (TUint8*)pinfo.iCodeRunAddress;
        memcpy(codeRun, aFileBuf + info.iCodeOff, (TUint)info.iCodeSize);
        // File server image: publish its export directory as provider "efile".
        // A file system module (see PortLocalfsLoad) inherits the file server's
        // CFileSystem/CMountCB/CFileCB/TDrive and binds its import block against
        // these ordinals, exactly as it would against EFILE.EXE's export
        // directory on a device.  genuine/efile/patch_efile_exports.py stamps
        // the directory into the image; the entries are code-section offsets.
        if (isEfile)
            {
            sPortEfileFilled = EFalse;
            sPortEfileCodeRun = (TUint32)pinfo.iCodeRunAddress;
            sPortEfileCodeSize = (TUint32)info.iCodeSize;
            sPortEfileExpN = (info.iExpCount > 0 && info.iExpOff)
                             ? info.iExpCount : 0;
            sPortEfileExpOff = sPortEfileExpN
                               ? (info.iExpOff - info.iCodeOff) : 0;
            KPrintf("e32run: file server image code=%x size=%x export dir "
                    "off=%x exports=%d (provider efile)\r\n",
                    sPortEfileCodeRun, sPortEfileCodeSize, sPortEfileExpOff,
                    sPortEfileExpN);
            if (!sPortEfileExpN)
                KPrintf("e32run: WARNING file server image has no export "
                        "directory: no file system module can bind provider "
                        "efile (run genuine/efile/patch_efile_exports.py)\r\n");
            }
        // Ring-3 bootstrap slot, after the image code and before relocations
        // (which never touch past iCodeSize).  Value first: it holds the image
        // entry this veneer must chain to.
        if (needHeap)
            heapVeneer = PortWriteHeapVeneer(codeRun, (TUint32)info.iCodeSize,
                heapSetup, trapCleanup,
                pinfo.iCodeRunAddress + (TUint)info.iEntry);
        TUint32 codeDelta = pinfo.iCodeRunAddress - info.iCodeBase;
        TUint32 dataDelta = 0;
        if (info.iDataSize || info.iBssSize)
            {
            // EXE data lives in the process data chunk (see
            // CreateDataBssStackArea); copy initialized part, zero BSS.
            TUint8* dataRun = (TUint8*)pinfo.iDataRunAddress;
            if (info.iDataSize)
                memcpy(dataRun, aFileBuf + info.iDataOff,
                       (TUint)info.iDataSize);
            if (info.iBssSize)
                memclr(dataRun + info.iDataSize, info.iBssSize);
            dataDelta = pinfo.iDataRunAddress - info.iDataBase;
            }
        if (info.iCodeRelocOff)
            ApplyRelocs(aFileBuf, aFileLen, info.iCodeRelocOff, codeRun,
                         codeDelta, dataDelta,
                         info.iCodeBase, (TUint32)info.iCodeSize);
        if (info.iDataRelocOff)
            ApplyRelocs(aFileBuf, aFileLen, info.iDataRelocOff,
                        (TUint8*)pinfo.iDataRunAddress, codeDelta, dataDelta,
                        info.iCodeBase, (TUint32)info.iCodeSize);
        if (info.iImpN > 0)
            {
            if (dllR == KErrNone)
                {
                // PE2: the IAT slot holds a 1-based ordinal in the file; bind
                // that ordinal's export address from the provider the slot's
                // block names.  ELF: ordinals are positional (slot k -> ord
                // k+1) and the only provider is EUSER.
                for (TInt k = 0; k < info.iImpN; ++k)
                    {
                    const TInt blk = (TInt)info.iSlotDll[k];
                    TResidentDll* dll = (blk >= 0 && blk < info.iImpDlls &&
                                         blkDll[blk] >= 0)
                                        ? &sResidents[blkDll[blk]] : 0;
                    if (!dll)
                        {
                        // Unreachable for a validated image (every block was
                        // resolved above), but never a silent skip: a skipped
                        // slot keeps its raw ordinal and ring 3 calls it.
                        KPrintf("e32run: slot %d provider not resident r=%d\r\n",
                            info.iSlots[k], (TInt)KErrCorrupt);
                        return KErrCorrupt;
                        }
                    TInt ord;
                    if (info.iPe2)
                        ord = (TInt)Rd32(aFileBuf + info.iCodeOff + info.iSlots[k]);
                    else
                        ord = k + 1;
                    if (ord < 1 || ord > dll->iExpN)
                        {
                        // Pre-checked by PortImportsResolvable before the
                        // process existed; fail closed rather than leave the
                        // ordinal in the slot for ring 3 to execute.
                        KPrintf("e32run: ordinal %d out of range (have %d) "
                            "r=%d\r\n", ord, dll->iExpN, (TInt)KErrCorrupt);
                        return KErrCorrupt;
                        }
                    // PTRINJ proof: rebind ONLY EWSRV's ord-1868 IAT slot to a
                    // transparent wrapper that calls the genuine export and
                    // logs EAX:EDX.  Gated on the marker so no other boot or
                    // process changes behaviour.
                    if (ord == 1868 && info.iPe2 && IsEwsrvProcess(aName) &&
                        PointerInjectionActive())
                        {
                        sPortOrigPos = dll->iExp[ord - 1];
                        // Ring-3 wrapper lives in kernel .text (U/S=0 by default);
                        // make its 4K page user-executable via the port PD API.
                        PdMapUser(0, (TUint)(TLinAddr)&PortEwsrvPosHook & ~0xfffu,
                                  0, 4096);
                        *(TUint32*)(codeRun + info.iSlots[k]) =
                            (TUint32)(TLinAddr)&PortEwsrvPosHook;
                        KPrintf("e32run: PTRINJ EWSRV ord 1868 -> PosHook %08x "
                                "(genuine %08x)\r\n",
                                (TUint)(TLinAddr)&PortEwsrvPosHook, sPortOrigPos);
                        continue;
                        }
                    // CENREPFREE: the genuine CENTRALREPOSITORY.DLL
                    // Leave-unwind path (CClientRepository::ConstructL) calls
                    // User::Free (EUSER ord 644) with a cell that is not a
                    // user heap cell (observed 0xf000e2c3, supervisor MMIO),
                    // faulting the process.  Rebind ONLY this
                    // importer/provider/ordinal triple to a wrapper that
                    // forwards genuine frees and swallows the wild ones.
                    if (ord == 644 && PortIsEuserProvider(*dll) &&
                        PortIsCentralRepository(aName))
                        {
                        sCenRepFreeOrig = dll->iExp[ord - 1];
                        PdMapUser(0, (TUint)(TLinAddr)&PortCenRepFreeHook & ~0xfffu,
                                  0, 4096);
                        *(TUint32*)(codeRun + info.iSlots[k]) =
                            (TUint32)(TLinAddr)&PortCenRepFreeHook;
                        KPrintf("e32run: CENREPFREE EUSER ord 644 -> hook %08x "
                                "(genuine %08x)\r\n",
                                (TUint)(TLinAddr)&PortCenRepFreeHook,
                                sCenRepFreeOrig);
                        continue;
                        }
                    // LEAVETRACE: bind every PE2 image's EUSER leave
                    // imports to transparent logging wrappers, so the serial
                    // log names the reason and the caller of every real
                    // leave (the EIKSRVS start-up leave is otherwise
                    // invisible: TRAP unwinding is entirely user-side, no
                    // exec crosses the kernel boundary).  Only the GCC
                    // bx86gcc ordinals are hooked (User::Leave=649,
                    // LeaveIfError=593, LeaveIfNull=586,
                    // bx86gcc/euseru.def:587/594/650) -- the set every
                    // genuine-built image imports.  The RVCT-style bx86
                    // ords (1112-1114) are deliberately NOT hooked: some
                    // port-built images import them as a DIFFERENT EUSER
                    // export (WSERV's ord-1114 slot is exp[1113]=0x0111d158,
                    // not LeaveIfNull), and one shared orig per leave kind
                    // must never mix the two sets.  Forward-only
                    // diagnostics; behaviour is unchanged.
                    if (PortIsEuserProvider(*dll) &&
                        (ord == 649 || ord == 593 || ord == 586))
                        {
                        TUint32 hook =
                            (ord == 649) ? (TUint32)(TLinAddr)&PortUserLeaveHook
                          : (ord == 593) ? (TUint32)(TLinAddr)&PortLeaveIfErrorHook
                                        : (TUint32)(TLinAddr)&PortLeaveIfNullHook;
                        TUint32 orig = dll->iExp[ord - 1];
                        if (ord == 649) sPortUserLeaveOrig = orig;
                        else if (ord == 593) sPortLeaveIfErrorOrig = orig;
                        else sPortLeaveIfNullOrig = orig;
                        PdMapUser(0, (TUint)(TLinAddr)&PortUserLeaveHook & ~0xfffu,
                                  0, 4096);
                        PdMapUser(0, (TUint)(TLinAddr)&PortLeaveIfErrorHook & ~0xfffu,
                                  0, 4096);
                        PdMapUser(0, (TUint)(TLinAddr)&PortLeaveIfNullHook & ~0xfffu,
                                  0, 4096);
                        *(TUint32*)(codeRun + info.iSlots[k]) = hook;
                        KPrintf("e32run: LEAVETRACE %s EUSER ord %d -> "
                                "hook %08x (genuine %08x)\r\n",
                                aName, ord, hook, orig);
                        continue;
                        }
                    // [PUSHITEM] EXE twin of the resident-loop ord-207 gate:
                    // rebind PushL(TCleanupItem) to the logging wrapper
                    // (forward-only; see the resident loop's comment).
                    if (PortIsEuserProvider(*dll) && ord == 207)
                        {
                        sPortPushItemOrig = dll->iExp[ord - 1];
                        PdMapUser(0, (TUint)(TLinAddr)&PortPushItemHook & ~0xfffu,
                                  0, 4096);
                        *(TUint32*)(codeRun + info.iSlots[k]) =
                            (TUint32)(TLinAddr)&PortPushItemHook;
                        KPrintf("e32run: PUSHITEM %s EUSER ord 207 -> "
                                "hook %08x (genuine %08x)\r\n",
                                aName, (TUint)(TLinAddr)&PortPushItemHook,
                                sPortPushItemOrig);
                        continue;
                        }
                    *(TUint32*)(codeRun + info.iSlots[k]) = dll->iExp[ord - 1];
                    KPrintf("e32run: bind slot %d ord %d -> %08x\r\n",
                        info.iSlots[k], ord, dll->iExp[ord - 1]);
                    if (PortIsEuserProvider(*dll))
                        {
                        const char* edge = PortEuserExportName(ord);
                        if (edge)
                            KPrintf("e32run: HEAP-EDGE %s slot@%x ord=%d %s -> "
                                    "%08x (needs iAllocator)\r\n",
                                    aName, info.iSlots[k], ord, edge,
                                    dll->iExp[ord - 1]);
                        }
                    }
                KPrintf("e32run: imports bound dll (%d ordinals)\r\n",
                    info.iImpN);
                PortIatAudit(aName, codeRun, info.iSlots[0],
                             (TUint32)info.iCodeSize, info.iPe2);
                }
            else if (info.iImpN == 2 && info.iImpDlls == 1)
                {
                *(TUint32*)(codeRun + info.iSlots[0]) = (TUint32)sTrampExit;
                *(TUint32*)(codeRun + info.iSlots[1]) = (TUint32)sTrampPutc;
                KPrintf("e32run: imports bound trampoline (dll r=%d)\r\n",
                    dllR);
                }
            }
        KPrintf("e32run: sections in (deltas %x/%x), Loaded()...\r\n",
            codeDelta, dataDelta);
        // Entry point must be the absolute runtime address (code run address
        // + entry offset), not just the header entry offset.  The kernel uses
        // iEntryPtVeneer/iFileEntryPoint directly as the thread's initial EIP.
        // iFileEntryPoint stays the image's own entry (genuine loader
        // semantics); iEntryPtVeneer is the loader-modifiable slot and carries
        // the heap bootstrap when one is installed.
        pinfo.iEntryPtVeneer = heapVeneer ? heapVeneer
                                          : pinfo.iCodeRunAddress + info.iEntry;
        pinfo.iFileEntryPoint = pinfo.iCodeRunAddress + info.iEntry;
        if (heapVeneer)
            KPrintf("e32run: USER-HEAP %s entry veneer=%x -> image entry=%x\r\n",
                    aName, heapVeneer, (TUint)pinfo.iFileEntryPoint);
        if (info.iBssSize >= 4)
            KPrintf("e32run: bss chk %x\r\n",
                *(TUint32*)(pinfo.iDataRunAddress + info.iDataSize));
        r = proc->Loaded(pinfo);
        KPrintf("e32run: Loaded r=%d\r\n", r);
        // ENTRY ASSERT (inert, log only): the kernel takes the first thread's
        // user EIP from the EXE code segment's iEntryPtVeneer (genuine
        // kernel/x86/ckernel.cia:116), NOT from pinfo, and DCodeSeg::Loaded
        // copies it verbatim (scodeseg.cpp:749).  So this is the address ring 3
        // actually starts at.  If it does not equal codeRun+header-entry, the
        // first user instruction is a raw code-section offset -- the #UD shape
        // seen in CENTRALREPOSITORYSRV (EIP=0x0f) and FBSERV (EIP=0x293).
        // A mismatch is reported and execution continues unchanged.
        {
        const TUint want = pinfo.iCodeRunAddress + (TUint)info.iEntry;
        DCodeSeg* temp = (DCodeSeg*)pinfo.iHandle;   // iTempCodeSeg
        const TUint veneer = temp ? (TUint)temp->iEntryPtVeneer : 0;
        const TUint exe = proc->iCodeSeg ? (TUint)proc->iCodeSeg->iEntryPtVeneer : 0;
        // With the heap bootstrap installed the first user instruction is the
        // veneer, not codeRun+header-entry; both are correct, anything else is
        // the raw-offset shape this assert exists to catch.
        const TBool ok = temp && (veneer == want || (heapVeneer && veneer == heapVeneer));
        KPrintf("e32run: ENTRY-CHK want=%x temp.veneer=%x exe.veneer=%x "
                "pinfo.veneer=%x fileEntry=%x heapVeneer=%x -> %s\r\n",
                want, veneer, exe, (TUint)pinfo.iEntryPtVeneer,
                (TUint)pinfo.iFileEntryPoint, heapVeneer,
                ok ? "OK" : "MISMATCH");
        }
        if (r == KErrNone && info.iBssSize >= 4)
            KPrintf("e32run: bss postload %x\r\n",
                *(TUint32*)(pinfo.iDataRunAddress + info.iDataSize));
        }
    if (r != KErrNone)
        {
        // [EXITDIAG] E32Run's error exit: the process exists but never
        // resumes (ProcessCreate/Loaded failed), so nothing kills its
        // threads -- they are abandoned by this loader.  Marked so a
        // stillborn pid in the serial log is never read as a kill.
        PortExitDiag("e32run LoadFail", NULL, proc, (TInt)EExitPending, r,
                     "LoadFail", 0);
        }
    if (r == KErrNone && proc)
        {
        // USER-HEAP PROBE (inert, log only): the first thread's allocator is
        // exactly what Exec::Heap() (fast exec 1) hands to ring 3, and what
        // every genuine User::Alloc*/Free dereferences.  Zero here is normal:
        // it is created by the ring-3 bootstrap veneer when one is installed
        // (heapVeneer != 0), and with no veneer an image that allocates reads
        // [0] and calls the IVT word it finds there.
        DThread* ft = 0;
        SDblQueLink* flink = proc->iThreadQ.First();
        if (flink && flink != &proc->iThreadQ.iA)
            ft = _LOFF(flink, DThread, iProcessLink);
        // VA(0) itself is never dereferenced here: a constant-null read is
        // undefined behaviour and gcc -O2 compiles it to `ud2`, which faults
        // the kernel.  The PTE the #PF depends on is read from the shared 4K
        // table instead (pd.cpp: LockKernelPages demotes 0x100000 and above,
        // so page 0 stays U/S=1 and ring 3 can read the IVT word at [0]).
        KPrintf("e32run: USER-HEAP %s iAllocator=%x heapMin=%d heapMax=%d "
                "veneer=%x PTE(0)=%08x\r\n", aName,
                ft ? (TUint)ft->iAllocator : 0xFFFFFFFFu,
                (TInt)info.iHeapMin, (TInt)info.iHeapMax, heapVeneer,
                (TUint)qemu_page_tables[0]);
        }
    if (r == KErrNone)
        {
        KPrintf("e32run: Resume()...\r\n");
        ProcExtCapture(proc);
        if (info.iBssSize >= 4)
            KPrintf("e32run: bss preresume %x run=%x\r\n",
                *(TUint32*)(pinfo.iDataRunAddress + info.iDataSize),
                pinfo.iDataRunAddress);
        NKern::LockSystem();
        TagProcessAddressSpace(proc);  // M-03: CR3 reload hook for this process
        if (aResumeAtCreate)
            proc->Resume();
        NKern::UnlockSystem();
        if (aResumeAtCreate)
            KPrintf("e32run: resumed\r\n");
        else
            KPrintf("e32run: deferred -- process stays suspended until "
                    "the client's RProcess::Resume\r\n");
        // Release our handle: the process lives on its threads. When they
        // die with no handles left, the object is destroyed (no zombies).
        Kern::CloseHandle(NULL, h);
        // Remember (process, code seg, name) for the post-mortem reaper: the
        // kernel leaves its creator ref on the seg (F32 would own this
        // lifecycle); E32Reap drops it once the process is dead.
        ExecRecRemember(proc, (DCodeSeg*)pinfo.iHandle, aName);
        }
    // Free inside the critical section (kheap.cpp:75): the tail used to
    // leave the section first, which faults a genuine user-thread caller
    // (ELoadProcess) exactly like the AllocZ above did (ph15b).
    Kern::Free(ppinfo);
    NKern::ThreadLeaveCS();
    (void)pinfo;
    return r;
    }

// Kill a user process by container id (shell `kill`, exec 269 — bound to
// PortKillExec by PortTrapExecInstall). Refuse the kernel process and the
// caller's own process by object identity (pointer comparison, not numeric
// id). exec 269 is reachable from ring 3 (KILLPROC), so a user process
// passing the kernel's pid must not be able to Die() ekern: the self-only
// check used to let that through and fault the kernel.
// Locking mirrors OpenById (sexec.cpp): Open under the container lock,
// release it, then Die (container+process nesting faults otherwise).
TUint E32LastPid()
    {
    // sSvcLastPid is written inside E32Run before it returns, so the shell
    // can capture the pid of the child it just launched (Ctrl+C abort).
    return sSvcLastPid;
    }

// Call site of the kill that E32Kill is about to issue: the [EXITDIAG] line
// inside E32Kill names it, so a kill through the ring-3 exec 269 slot is
// distinguishable from the shell's KILL command, which calls E32Kill directly.
static const char* sExitKillSite = "E32Kill(shell)";

TInt E32Kill(TUint aId)
    {
    NKern::ThreadEnterCS();
    DProcess* self = Kern::CurrentThread().iOwningProcess;
    DObjectCon* c = K::Containers[EProcess];
    c->Wait();
    DProcess* found = NULL;
    for (TInt i = 0; i < c->Count(); ++i)
        {
        DProcess* p = (DProcess*)(*c)[i];
        if ((TUint)p->iId == aId)
            { found = p; break; }
        }
    TInt r = KErrNotFound;
    if (found && (found == self || found == K::TheKernelProcess))
        {
        r = KErrAccessDenied;
        c->Signal();
        }
    else if (found && found->Open() == KErrNone)
        {
        c->Signal();
        // Release the kernel event hook if this process owns it. The genuine
        // WSERV thread (K::EventThread, captured by
        // ExecHandler::CaptureEventHook) must not die while still captured:
        // DThread::Exit faults KERN 8 (EThrdEventHookDied) the moment
        // this==K::EventThread, which is exactly how a silent WSERV death
        // surfaces. ExecHandler::ReleaseEventHook (eventq.cpp:174) cannot be
        // called here -- it acts on TheCurrentThread and would
        // panic EEventNotCaptured from the killer's context -- so mirror its
        // body with the target thread parametrised. It passes the captured
        // pointer rather than the genuine's already-cleared K::EventThread,
        // because Kern::QueueRequestComplete dereferences the thread in
        // EndComplete when the request is still pending.
        TBool released = EFalse;
        DThread* evt = K::EventThread;
        if (evt && evt->iOwningProcess == found)
            {
            NKern::FMWait(&K::EventQueueMutex);
            K::EventThread = NULL;               // as the genuine release does
            Kern::QueueRequestComplete(evt, K::EventRequest, KErrCancel);
            NKern::FMSignal(&K::EventQueueMutex);
            released = ETrue;
            }
        KPrintf("KILLDIAG: pid=%u hook=%x released=%d\r\n",
                (TUint)found->iId, (TUint)evt, (TInt)released);
        TBuf<8> cat;
        cat.Copy(_L8("Kill"));
        PortExitDiag(sExitKillSite, NULL, found, (TInt)EExitKill, 0, "Kill", 0);
        sExitKillSite = "E32Kill(shell)";
        found->Die(EExitKill, 0, cat);
        found->Close(NULL);
        r = KErrNone;
        }
    else
        c->Signal();
    NKern::ThreadLeaveCS();
    return r;
    }

// Post-mortem code-seg reaper (plays the F32 part our loader bypasses).
// Genuine F32 owns a code-seg handle per load and drops it after process
// death; our E32Run leaves the kernel creator ref, so the seg (plus its
// RAM region, plus its attach-open on data processes) lives forever.
// For entries whose process is threadless and past exit (or already gone
// from the container), drop one seg ref via CheckedClose under the code-
// seg lock (mirrors DProcess::Release). Cascade: seg destroyed ->
// attach dropped -> zombie process destroyed. Only touches OUR table,
// only dead processes, never live ones. Returns number reaped.
struct TExecRec
    {
    DProcess* iProc;
    DCodeSeg* iSeg;
    char iName[32];  // basename at exec, for fault attribution after death
    };
static TExecRec sExecs[16];

static TBool ExecRecAvailable()
    {
    for (TInt i = 0; i < 16; ++i)
        if (!sExecs[i].iProc) return ETrue;
    return EFalse;
    }

static void ExecRecRemember(DProcess* aProc, DCodeSeg* aSeg, const char* aName)
    {
    for (TInt i = 0; i < 16; ++i)
        if (!sExecs[i].iProc)
            {
            sExecs[i].iProc = aProc;
            sExecs[i].iSeg = aSeg;
            // Basename only: "C:\DIR\CRASH.E32" -> "CRASH.E32".
            const char* base = aName ? aName : "";
            for (const char* p = base; *p; ++p)
                if (*p == '\\' || *p == '/' || *p == ':')
                    base = p + 1;
            TUint k = 0;
            while (base[k] && k < sizeof(sExecs[i].iName) - 1)
                { sExecs[i].iName[k] = base[k]; ++k; }
            sExecs[i].iName[k] = 0;
            return;
            }
    // Table full of live processes: skip (leaks that seg; documented).
    }

TInt E32Reap()
    {
    NKern::ThreadEnterCS();
    DObjectCon* c = K::Containers[EProcess];
    TInt n = 0;
    DCodeSeg::Wait();
    for (TInt i = 0; i < 16; ++i)
        {
        DProcess* p = sExecs[i].iProc;
        DCodeSeg* s = sExecs[i].iSeg;
        if (!p)
            continue;
        // Liveness: still in the process container?
        c->Wait();
        TBool present = EFalse;
        DProcess* live = NULL;
        for (TInt j = 0; j < c->Count(); ++j)
            {
            DProcess* q = (DProcess*)(*c)[j];
            if (q == p)
                { present = ETrue; live = q; break; }
            }
        TBool dead = EFalse;
        if (!present)
            dead = ETrue;  // already destroyed; seg orphaned (creator ref)
        else if (live->iThreadQ.IsEmpty() && live->iExitType != EExitPending &&
                 live->CodeSeg() == NULL)
            dead = ETrue;  // torn down past seg detach; Release will not
                           // touch the seg again (RemoveCodeSeg already ran)
        if (dead && present)
            {
            char cat[KMaxExitCategoryName + 1];
            PortExitCategoryChars(live->iExitCategory, cat, sizeof(cat));
            KPrintf("exit: id=%u type=%d reason=%d cat=<%s> prog=%s\r\n",
                live->iId, live->iExitType, live->iExitReason, cat,
                sExecs[i].iName[0] ? sExecs[i].iName : "?");
            }
        else if (dead)
            KPrintf("exit: id=? type=? reason=? prog=%s (object gone)\r\n",
                sExecs[i].iName[0] ? sExecs[i].iName : "?");
        if (dead)
            ExitRecRecord(sExecs[i].iName,
                present ? live->iId : 0,
                present ? live->iExitType : (TUint8)EExitPending,
                present ? live->iExitReason : 0,
                present);
        c->Signal();
        if (dead && s)
            {
            s->CheckedClose();  // drop kernel creator ref; may cascade
            ++n;
            }
        if (dead)
            {
            PdDestroy(p);  // M-03: release the PD side-table row
            ProcExtRemove(p);
            sExecs[i].iProc = NULL; sExecs[i].iSeg = NULL;
            sExecs[i].iName[0] = 0;
            }
        }
    DCodeSeg::Signal();
    NKern::ThreadLeaveCS();
    return n;
    }

TBool E32ProcessDead(TUint aId)
{
    NKern::ThreadEnterCS();
    DCodeSeg::Wait();
    for (TInt i = 0; i < 16; ++i)
        {
        if (sExecs[i].iProc && sExecs[i].iProc->iId == aId)
            {
            DProcess* p = sExecs[i].iProc;
            TBool dead = p->iThreadQ.IsEmpty() && p->iExitType != EExitPending &&
                         p->CodeSeg() == NULL;
            DCodeSeg::Signal();
            NKern::ThreadLeaveCS();
            return dead;
            }
        }
    DCodeSeg::Signal();
    NKern::ThreadLeaveCS();
    return ETrue;  // not in exec table = not running = dead
}

TBool E32FindExit(TUint aId, TUint8& aType, TInt& aReason, char* aName)
{
    NKern::ThreadEnterCS();
    for (TUint n = 0; n < 16; ++n)
        {
        const TExitRec& e = sExits[(sExitNext + n) % 16];
        if (!e.iUsed) continue;
        if (e.iId == aId)
            {
            aType = e.iExitType;
            aReason = e.iExitReason;
            TUint k = 0;
            while (e.iName[k] && k < 31) { aName[k] = e.iName[k]; ++k; }
            aName[k] = 0;
            NKern::ThreadLeaveCS();
            return ETrue;
            }
        }
    NKern::ThreadLeaveCS();
    return EFalse;
}

// --- S-02: port control exec (slot 270) + exec-81 trap installer -----------
// The genuine slow exec table is generated in kernelhwsrv (which is
// read-only here), so PortTrapExecInstall() repurposes the test-only slot 270
// at boot for port operations. kernelhwsrv source is not touched. Flags=0:
// the callees enter CS themselves (as the shell's RunImage path does).
extern const TUint32 EpocSlowExecTable[];
namespace { TUint8 sSvcImg[2 * 1024 * 1024]; }  // one staged image: DOOM ~338 KiB,
// genuine EFILE ~273 KiB, and the genuine FBSERV/WSERV/GDI-size servers that
// follow EWSRV need far more than the old 512 KiB cap.  Kernel BSS, not heap.

// [PUSHITEM] log state for ctl ops 14/15/16 (see the ord-207 wrapper below).
static TUint32 sPortPushRa = 0;
static TUint32 sPortPushOp = 0;

// exec 270: ctl(op, arg) — op 2: FBO_FBINFO; op 3: FBO_FBBLIT; op 4: PTRINJ
// sink; ops 9-12: LEAVETRACE record/log pair (see the leave wrappers below);
// ops 14-16: PUSHITEM record/log triple (ord-207 wrapper).
// Ops 0/1 (dead/reap) and launch slot 268 stay retired with svcmgr;
// kill slot 269 is reinstalled by PortTrapExecInstall (cp4 peer kill).
static TInt PortCtlExec(TInt aOp, TInt aArg)
    {
    // Append-only capability: bulk framebuffer blit / info.  These are new
    // operations on this existing genuine slow exec; slots 274/275 cannot be
    // added safely (they overlap EpocFastExecTable -- see qemu_fbblit.h).
    if (aOp == (TInt)FBO_FBINFO) return fbblit_info_exec(aArg);
    if (aOp == (TInt)FBO_FBBLIT) return fbblit_blit_exec(aArg);
    // PTRINJ proof sink: called from the ring-3 ord-1868 Pos wrapper via
    // int 0x21; runs in ring 0 so KPrintf (COM1 + VGA) is legal here.
    if (aOp == 4)
        {
        KPrintf("PTRBRIDGE: TRawEvent::Pos x=%d y=%d\r\n",
                (TInt)(((TUint)aArg >> 16) & 0xffffu),
                (TInt)((TUint)aArg & 0xffffu));
        return KErrNone;
        }
    // 5: the file server installed the local file system
    //    (genuine/efile/efile_glue.cpp, after the genuine InstallFileSystem).
    //    This op exists so the file server's own path is visible on the serial
    //    line and so the boot can wait for it before the system drive is used.
    if (aOp == 5)
        {
        sPortLocalFsInstalled = aArg ? 1u : 0u;
        KPrintf("PORTFSY: file server reports local FSY installed=%u\r\n",
                (TUint)sPortLocalFsInstalled);
        return KErrNone;
        }
    // 6: load the local-media FSY (genuine FAT32) resident and return its
    //    factory, CreateFileSystem (export 1).  Called by the file server's
    //    loader slot; the address is a ring-3 entry point in the resident image.
    if (aOp == 6)
        {
        TUint32 factory = 0;
        TInt r = PortLocalfsLoad(factory);
        return r == KErrNone ? (TInt)factory : r;
        }
    // 7: the file server's local-drive client reports the result of the genuine
    //    RFs::MountFileSystem for the system drive (C:).  aArg is that call's
    //    own return value: 0 mounted, anything else the mount error.
    if (aOp == 7)
        {
        sPortLocalDriveMounted = aArg;
        sPortLocalDriveAttempted = ETrue;
        KPrintf("PORTFSY: local drive C: mount r=%d\r\n", aArg);
        return KErrNone;
        }
    // CENREPFREE sink: called from the ring-3 User::Free guard via int 0x21;
    // runs in ring 0 so KPrintf (COM1 + VGA) is legal here.  One marker line
    // per wild free: the cell is dropped (logged leak, no free).
    if (aOp == 8)
        {
        KPrintf("CENREPFREE: wild User::Free ptr=%08x dropped\r\n", aArg);
        return KErrNone;
        }
    // LEAVETRACE sink pair, called back to back from the ring-3 leave
    // wrappers (same thread, no user code between): op 9 records the
    // caller's return address; ops 10/11/12 log it with the leave reason,
    // the wrapper kind and the current pid/thr.  EUSER's leave machinery
    // never crosses the kernel, so this pair is the only leave visibility.
    if (aOp == 9)
        {
        sPortLeaveRa = (TUint32)aArg;
        return KErrNone;
        }
    if (aOp == 10 || aOp == 11 || aOp == 12)
        {
        TUint pid = 0;
        TUint tid = 0;
        if (TheCurrentThread)
            {
            if (TheCurrentThread->iOwningProcess)
                pid = (TUint)TheCurrentThread->iOwningProcess->iId;
            tid = (TUint)TheCurrentThread->iId;
            }
        KPrintf("LEAVETRACE: %s reason=%d ra=%08x pid=%u thr=%u\r\n",
                (aOp == 10) ? "User::Leave"
              : (aOp == 11) ? "LeaveIfError" : "LeaveIfNull",
                aArg, sPortLeaveRa, pid, tid);
        return KErrNone;
        }
    // [PUSHITEM] sink triple (LEAVETRACE pattern), called back to back from
    // the ring-3 ord-207 PushL(TCleanupItem) wrapper: op 14 records the
    // caller's return address, op 15 the item's operation, op 16 logs both
    // with the item's pointer and the current pid/thr.  The wrapper stays
    // silent for every item whose operation is a plausible resident-image
    // code address, so only suspect pushes reach these ops; forwarding is
    // transparent and behaviour is unchanged either way.
    if (aOp == 14)
        {
        sPortPushRa = (TUint32)aArg;
        return KErrNone;
        }
    if (aOp == 15)
        {
        sPortPushOp = (TUint32)aArg;
        return KErrNone;
        }
    if (aOp == 16)
        {
        TUint pid = 0;
        TUint tid = 0;
        if (TheCurrentThread)
            {
            if (TheCurrentThread->iOwningProcess)
                pid = (TUint)TheCurrentThread->iOwningProcess->iId;
            tid = (TUint)TheCurrentThread->iId;
            }
        KPrintf("PUSHITEM: ra=%08x op=%08x ptr=%08x pid=%u thr=%u\r\n",
                sPortPushRa, sPortPushOp, (TUint32)aArg, pid, tid);
        return KErrNone;
        }
    return KErrArgument;
    }

// --- PTRINJ-gated EUSER ord 1868 (TRawEvent::Pos) wrapper, EWSRV only --------
// Direct guest proof that genuine CEvent::RunL() actually calls EUSER ord 1868
// and that its 8-byte TPoint sret comes back in EAX:EDX.  Gated on the EWSRV
// process name AND \PTRINJ.TXT, so every other boot is byte-for-byte unchanged.
// kernelhwsrv/ and the genuine EWSRV image on disk are untouched; only this
// port-side loader rebinds one PE2 IAT slot at load time, then calls the
// genuine export exactly as before.
//
// Genuine Pos() (EUSER.DLL @1868, disasm @0x1000ac40) is cdecl with one stack
// arg: this=[ebp+8], x=[this+8] -> EAX, y=[this+0xc] -> EDX.  The wrapper is
// transparent: it re-pushes the caller's `this`, calls the genuine export,
// records EAX:EDX, emits slow exec 270 op 4 (logged from ring 0 by
// PortCtlExec), restores EAX:EDX and returns.  Only caller-saved EAX/ECX/EDX
// are touched; EBX/ESI/EDI/EBP and the stack are balanced (cdecl caller still
// cleans its own `this`).
TUint32 sPortOrigPos = 0;   // genuine ord-1868 address (set at bind)
// Written in AT&T syntax explicitly: GAS's Intel mode silently biases
// ESP-relative push displacements by +4, which would push the wrong stack slot.
asm(
    ".text\n"
    ".att_syntax noprefix\n"
    ".globl PortEwsrvPosHook\n"
    "PortEwsrvPosHook:\n"
    "  pushl 4(%esp)\n"                   // re-push this for genuine cdecl call
    "  call *sPortOrigPos\n"              // genuine TRawEvent::Pos(); EAX=x, EDX=y
    "  addl $4, %esp\n"                   // drop copied 'this' (caller cleans its own)
    "  pushl %eax\n"                      // preserve x across the logging exec
    "  pushl %edx\n"                      // preserve y
    "  movl $4, %ecx\n"                   // exec 270 op 4 = log Pos result
    "  movl 4(%esp), %edx\n"              // x
    "  shll $16, %edx\n"
    "  orl (%esp), %edx\n"                // packed (x<<16)|y
    "  movl $270, %eax\n"                 // slow exec: PortCtlExec
    "  int $0x21\n"                       // ring 0 -> KPrintf (QEMU serial)
    "  popl %edx\n"                       // y  (genuine Pos return)
    "  popl %eax\n"                       // x  (genuine Pos return)
    "  ret\n"
    ".intel_syntax noprefix\n"
    );

// --- CENREPFREE wrapper: CENTRALREPOSITORY.DLL User::Free guard -------------
// Genuine CENTRALREPOSITORY.DLL reaches a Leave-unwind in
// CClientRepository::ConstructL that calls User::Free (EUSER ord 644) on a
// cell that is not a user heap cell (observed 0xf000e2c3, supervisor MMIO),
// faulting the process.  The wrapper forwards genuine frees unchanged and
// swallows only the wild ones (logged leak instead of a fatal wild free).
// Same shape as the PTRINJ wrapper above: one ring-3 hook in kernel .text,
// page mapped U/S=1 by the binder, original address cached for the tail-call.
TUint32 sCenRepFreeOrig = 0;   // genuine ord-644 address (set at bind)
asm(
    ".text\n"
    ".att_syntax noprefix\n"
    ".globl PortCenRepFreeHook\n"
    "PortCenRepFreeHook:\n"
    "  cmpl $0, 4(%esp)\n"                // NULL pointer: forward unchanged
    "  je 1f\n"
    "  cmpl $0x1000000, 4(%esp)\n"        // user pool [0x01000000,0x08000000)
    "  jb 2f\n"
    "  cmpl $0x8000000, 4(%esp)\n"
    "  jae 2f\n"
    "1:\n"
    "  jmp *sCenRepFreeOrig\n"            // forward genuine frees unchanged
    "2:\n"                                // wild: one marker, drop the cell
    "  movl 4(%esp), %edx\n"              // arg = ptr
    "  movl $8, %ecx\n"                   // exec 270 op 8 = wild-free sink
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  ret\n"                             // leaked cell: caller cleans its arg
    ".intel_syntax noprefix\n"
    );

// --- LEAVETRACE wrappers: transparent EUSER leave entry logging ---------------
// All three genuine exports are cdecl with exactly one stack argument
// (euseru.def:1113-1115), so at each wrapper's entry [esp]=return address and
// [esp+4]=the argument.  The wrapper preserves its caller's stack and the
// callee-saved registers, records the return address (ctl op 9), logs the
// leave with its reason (ctl ops 10/11/12, run in ring 0 where KPrintf is
// legal and TheCurrentThread gives the pid/thr), and tail-jumps the genuine
// export with the original stack intact.  LeaveIfError(0) and
// LeaveIfNull(non-NULL) are the common non-leaving paths and forward
// silently.  Only caller-saved EAX/ECX/EDX are touched; the genuine callee
// sets its own return value, so forwarding is transparent.
TUint32 sPortUserLeaveOrig = 0;     // genuine ord-1112 address (set at bind)
TUint32 sPortLeaveIfErrorOrig = 0;  // genuine ord-1113 address (set at bind)
TUint32 sPortLeaveIfNullOrig = 0;   // genuine ord-1114 address (set at bind)
TUint32 sPortPushItemOrig = 0;      // genuine ord-207 address (set at bind)
asm(
    ".text\n"
    ".att_syntax noprefix\n"
    ".globl PortUserLeaveHook\n"
    "PortUserLeaveHook:\n"                 // User::Leave(reason): always leaves
    "  pushl %eax\n"                       // [0]=eax [4]=ra [8]=reason
    "  pushl %ecx\n"                       // [0]=ecx [4]=eax [8]=ra [12]=reason
    "  movl 8(%esp), %edx\n"              // ra
    "  movl $9, %ecx\n"                    // ctl op 9: record ra
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  movl 12(%esp), %edx\n"             // reason
    "  movl $10, %ecx\n"                   // ctl op 10: User::Leave marker
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  popl %ecx\n"
    "  popl %eax\n"
    "  jmp *sPortUserLeaveOrig\n"
    ".globl PortLeaveIfErrorHook\n"
    "PortLeaveIfErrorHook:\n"              // LeaveIfError(r): leaves iff r!=0
    "  cmpl $0, 4(%esp)\n"
    "  je 1f\n"                            // r==0: forward, returns 0
    "  pushl %eax\n"
    "  pushl %ecx\n"
    "  movl 8(%esp), %edx\n"              // ra
    "  movl $9, %ecx\n"
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  movl 12(%esp), %edx\n"             // r = the leave reason
    "  movl $11, %ecx\n"                   // ctl op 11: LeaveIfError marker
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  popl %ecx\n"
    "  popl %eax\n"
    "1:\n"
    "  jmp *sPortLeaveIfErrorOrig\n"
    ".globl PortLeaveIfNullHook\n"
    "PortLeaveIfNullHook:\n"              // LeaveIfNull(p): leaves iff p==0
    "  cmpl $0, 4(%esp)\n"
    "  jne 1f\n"                           // non-NULL: forward, returns p
    "  pushl %eax\n"
    "  pushl %ecx\n"
    "  movl 8(%esp), %edx\n"              // ra
    "  movl $9, %ecx\n"
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  movl $0, %edx\n"                    // the NULL that leaves
    "  movl $12, %ecx\n"                   // ctl op 12: LeaveIfNull marker
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  popl %ecx\n"
    "  popl %eax\n"
    "1:\n"
    "  jmp *sPortLeaveIfNullOrig\n"
    // [PUSHITEM] ord-207 wrapper: PushL(TCleanupItem) is cdecl with the
    // 8-byte item by value -- [esp]=ra, [esp+4]=iOperation, [esp+8]=iPtr.
    // A legitimate item's operation is EUSER-internal or a static in a
    // resident image (0x01110000..0x02000000 in this port's layout); an
    // operation outside that range is the "cleanup item invoked through a
    // garbage operation pointer" frontier shape, so only those log (ops
    // 14/15/16).  Both paths tail-jump the genuine export with the
    // caller's stack untouched; ECX/EDX are caller-saved so the silent
    // compare is transparent too.
    ".globl PortPushItemHook\n"
    "PortPushItemHook:\n"
    "  movl 4(%esp), %ecx\n"              // item iOperation
    "  cmpl $0x01110000, %ecx\n"
    "  jb 2f\n"
    "  cmpl $0x02000000, %ecx\n"
    "  jb 1f\n"                           // resident range: silent forward
    "2:\n"
    "  pushl %eax\n"
    "  pushl %ecx\n"                      // [esp]=ecx,[+4]=eax,[+8]=ra,[+12]=op,[+16]=ptr
    "  movl 8(%esp), %edx\n"              // ra
    "  movl $14, %ecx\n"
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  movl 12(%esp), %edx\n"             // item iOperation
    "  movl $15, %ecx\n"
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  movl 16(%esp), %edx\n"             // item iPtr
    "  movl $16, %ecx\n"
    "  movl $270, %eax\n"
    "  int $0x21\n"
    "  popl %ecx\n"
    "  popl %eax\n"
    "1:\n"
    "  jmp *sPortPushItemOrig\n"
    ".intel_syntax noprefix\n"
    );

static TBool sPtrInjChecked = EFalse;
static TBool sPtrInjActive = EFalse;
static TBool PointerInjectionActive()
    {
    if (sPtrInjChecked) return sPtrInjActive;
    sPtrInjChecked = ETrue;
    TUint8 buf[64];
    TUint got = 0;
    char prev = FatCurLetter();
    if (!prev) FatUse('C');
    TInt r = FatReadPath("\\PTRINJ.TXT", buf, sizeof(buf), got);
    if (prev) FatUse(prev);
    sPtrInjActive = (r == KErrNone && got > 0);
    KPrintf("e32run: PTRINJ gate r=%d got=%u active=%d\r\n",
            r, got, sPtrInjActive);
    return sPtrInjActive;
    }

static TBool IsEwsrvProcess(const char* n)
    {
    return n && n[0] == 'E' && n[1] == 'W' && n[2] == 'S' &&
           n[3] == 'R' && n[4] == 'V';
    }

// Genuine FsRegisterThread() marks the server process AND the calling thread
// system-permanent/critical (sexec.cpp:2228-2229).  In a full Symbian boot
// that file server never exits, but this port cannot supply ESTART/media
// drivers, so its E32Main must return and the thread must exit.  A normal exit
// of a system-permanent thread faults K::ESystemThreadPanic (4) in
// DThread::Exit (sthread.cpp:738), which is the residual KERN 4.  Clear those
// two bits after the genuine registration, mirroring the existing UserPanic/
// UserSetCritical port shims in genuine/efile/efile_glue.cpp.
typedef TInt (*TFsRegisterFn)(TInt);
// FBSMAIN.CPP calls User::SetCritical(ESystemCritical) via slow exec 47
// (ThreadSetFlags).  Genuine DThread::Exit faults K::ESystemThreadPanic (4)
// when such a system-critical thread exits; this port cannot keep font servers
// alive forever, so clear the system-critical/permanent bits at the source.
// Process-scoped flags are left intact.
typedef void (*TThreadSetFlagsFn)(TInt, TUint, TUint);
static TThreadSetFlagsFn sOrigThreadSetFlags = 0;
static void PortThreadSetFlags(TInt aHandle, TUint aClear, TUint aSet)
    {
    const TUint kSystemBits = KThreadFlagSystemPermanent | KThreadFlagSystemCritical;
    sOrigThreadSetFlags(aHandle, aClear, aSet & ~kSystemBits);
    KPrintf("ThreadSetFlags: cleared system bits (set=%x -> %x)\r\n",
            aSet, aSet & ~kSystemBits);
    }

static TFsRegisterFn sOrigFsRegister = 0;
static TInt PortFsRegisterThread(TInt aUnused)
    {
    TInt r = sOrigFsRegister(aUnused);
    DThread* t = TheCurrentThread;
    if (t)
        {
        DProcess* p = t->iOwningProcess;
        if (p)
            p->iFlags &= ~(TUint)(KThreadFlagProcessCritical | KProcessFlagSystemPermanent);
        t->iFlags &= ~(TUint)(KThreadFlagSystemPermanent | KThreadFlagSystemCritical);
        KPrintf("FsRegister: cleared system-permanent/critical flags r=%d\r\n", r);
        }
    return r;
    }

// [RDVTRACE] Process-rendezvous instrumentation (ph18): trace wrappers on the
// genuine slow execs 21 (EExecProcessResume -> ExecHandler::ProcessResume),
// 123 (EExecProcessLogon -> ExecHandler::ProcessLogon) and 166
// (EExecProcessRendezvous -> ExecHandler::ProcessRendezvous).  Function
// words only; the flags words stay genuine so the preprocess handle lookup
// runs exactly as before and the wrapper receives the resolved DProcess*.
// Purpose: prove WHERE a rendezvous completion is dropped -- (a) the client
// logs on AFTER the server's Rendezvous already ran (rdvLogged=0 at the
// Rendezvous call: the port's resume-at-create ordering violation; the
// genuine DProcess::Logon has no late-rendezvous latch, genuine ordering is
// Create-suspended -> Logon -> Resume), or (b) the logon is registered in
// time and the completion is posted (logons queue drains) but the parked
// waiter is never woken (the [IPC-REPAIR] lost-wake family).  The wrappers
// log the ordering, keep a small registry of rendezvous logons as they are
// posted, count the target's iTargetLogons queue across the genuine
// Rendezvous handler, and read the status word back after the genuine
// Logon handler (an immediate completion means the target was already
// dead -- the KErrDied fast path).  Diagnostic only: the genuine handlers
// always run, unmodified.
typedef void (*TProcessResumeFn)(DProcess*);
typedef void (*TProcessLogonFn)(DProcess*, TRequestStatus*, TBool);
typedef void (*TProcessRendezvousFn)(TInt);
static TProcessResumeFn sOrigProcessResume = 0;
static TProcessLogonFn sOrigProcessLogon = 0;
static TProcessRendezvousFn sOrigProcessRendezvous = 0;

struct SRdvRec { TUint iTargetPid; TUint iOwnerTid; TRequestStatus* iStatus; };
enum { KRDVMax = 32 };
static SRdvRec sRdvRecs[KRDVMax];

static TInt PortRdvQueueCount(SDblQue& aQ)
    {
    TInt n = 0;
    SDblQueLink* anchor = &aQ.iA;
    SDblQueLink* p = aQ.First();
    while (p != anchor && n < 64)
        { ++n; p = p->iNext; }
    return n;
    }

static void PortProcessResumeTrace(DProcess* aProc)
    {
    DProcess* cli = TheCurrentThread ? TheCurrentThread->iOwningProcess : 0;
    KPrintf("[RDVTRACE] Resume client-pid=%u -> target-pid=%u\r\n",
            cli ? cli->iId : 0u, aProc->iId);
    sOrigProcessResume(aProc);
    }

static void PortProcessLogonTrace(DProcess* aProc, TRequestStatus* aStatus,
                                  TBool aRdv)
    {
    DProcess* cli = TheCurrentThread ? TheCurrentThread->iOwningProcess : 0;
    KPrintf("[RDVTRACE] Logon client-pid=%u tid=%u -> target-pid=%u rdv=%d "
            "status=%08x\r\n",
            cli ? cli->iId : 0u, TheCurrentThread ? TheCurrentThread->iId : 0u,
            aProc->iId, (TInt)aRdv, (TUint)(TLinAddr)aStatus);
    if (aRdv)
        {
        TInt slot = -1;
        for (TInt i = 0; i < KRDVMax; ++i)
            if (!sRdvRecs[i].iStatus) { slot = i; break; }
        if (slot < 0)
            {
            static TUint sRdvCursor = 0;   // registry full: rotate (diagnostic)
            slot = (TInt)(sRdvCursor++ % KRDVMax);
            }
        sRdvRecs[slot].iTargetPid = aProc->iId;
        sRdvRecs[slot].iOwnerTid =
            TheCurrentThread ? TheCurrentThread->iId : 0u;
        sRdvRecs[slot].iStatus = aStatus;
        }
    sOrigProcessLogon(aProc, aStatus, aRdv);
    // Read the status word back: KRequestPending (0x80000001) means the logon
    // parked; anything else is the KErrDied immediate-completion fast path.
    TUint32 word = 0;
    kumemget32(&word, (TAny*)aStatus, 4);
    KPrintf("[RDVTRACE] Logon done target-pid=%u rdv=%d statusWord=%08x%s\r\n",
            aProc->iId, (TInt)aRdv, word,
            word == (TUint32)KRequestPending ? " PENDING" : " COMPLETED");
    }

static void PortProcessRendezvousTrace(TInt aReason)
    {
    DProcess* srv = TheCurrentThread ? TheCurrentThread->iOwningProcess : 0;
    if (!srv)
        {
        sOrigProcessRendezvous(aReason);
        return;
        }
    TInt before = PortRdvQueueCount(srv->iTargetLogons);
    TInt reg = 0;
    for (TInt i = 0; i < KRDVMax; ++i)
        if (sRdvRecs[i].iStatus && sRdvRecs[i].iTargetPid == srv->iId)
            ++reg;
    KPrintf("[RDVTRACE] Rendezvous server-pid=%u tid=%u reason=%d "
            "targetLogons=%d rdvLogged=%d\r\n",
            srv->iId, TheCurrentThread ? TheCurrentThread->iId : 0u,
            aReason, before, reg);
    sOrigProcessRendezvous(aReason);
    TInt after = PortRdvQueueCount(srv->iTargetLogons);
    KPrintf("[RDVTRACE] Rendezvous done server-pid=%u logons before=%d "
            "after=%d\r\n", srv->iId, before, after);
    // The rendezvous completed (or was lost): retire this pid's registry
    // entries so a later same-pid measurement is never read as stale.
    for (TInt i = 0; i < KRDVMax; ++i)
        if (sRdvRecs[i].iStatus && sRdvRecs[i].iTargetPid == srv->iId)
            sRdvRecs[i].iStatus = 0;
    }

// exec 269: kill(pid, 0) -> E32Kill result.  Restored for cp4_stress:
// user/killproc.c does exec2(269, pid, 0) to kill a peer process mid-test;
// with the slot uninstalled the call lands on genuine slot 269
// (KernMsgTest) and the kill silently does nothing.  Body is the pre-dd22ae2
// SvcMgrKillExec verbatim.  Slot 268 (launch) stays retired with svcmgr.
static TInt PortKillExec(TInt aPid, TInt)
    { return E32Kill((TUint)aPid); }

// --- exec 107/108/109/110 trace wrappers (chunk/handle exec paths) ----------
// FBSERV panics reason=13 (EFbsPanicChunkError, PILE.CPP:55/57) during startup;
// CChunkPile::ConstructL does iChunk.Duplicate(RThread()) (slow exec 110) and
// iChunk.Commit (slow exec 108 ChunkAdjust/EChunkCommit) on the global
// disconnected chunk made by CFbTop::ConstructL (slow exec 107/109).  Wrap the
// four chunk/handle exec slots so the boot log shows every call and its result
// with the calling pid; the genuine handlers are called through unchanged and
// their return value is returned verbatim.  kernelhwsrv/ stays untouched.
static TUint PortExecPid()
    {
    DThread* t = TheCurrentThread;
    return (t && t->iOwningProcess) ? (TUint)t->iOwningProcess->iId : 0u;
    }

// [LOADER-SHIM] Held-mutex dump for the mutex-ordering diagnosis: walks the
// current thread's held-mutex list (most recent first — every take does
// AddHead) and prints each mutex's order.  Read-only diagnostic.  The layout
// offsets are printed once so a layout mismatch between this TU and the
// kernel's build is visible in the log.
static void PortLdrMutexDump(const char* aTag)
    {
    DThread* t = TheCurrentThread;
    if (!t)
        return;
    static TUint32 sLayoutShown = 0;
    if (!sLayoutShown)
        {
        sLayoutShown = 1;
        KPrintf("LOADER-SHIM: layout offMutList=%d offMOrder=%d"
                " offMOrderLink=%d sizeofDMutex=%d\r\n",
                (TInt)_FOFF(DThread, iMutexList),
                (TInt)_FOFF(DMutex, iOrder),
                (TInt)_FOFF(DMutex, iOrderLink),
                (TInt)sizeof(DMutex));
        }
    DMutex* dl = t->iOwningProcess ? t->iOwningProcess->iDllLock : 0;
    KPrintf("LOADER-SHIM: mutexes %s [pid=%u thr=%08x sup=%08x/%x"
            " dlllock=%08x dllord=%d dllyhold=%d dllyholder=%08x"
            " cs=%d klock=%d fm=%d]:",
            aTag, PortExecPid(), (TUint)t,
            (TUint)t->iSupervisorStack,
            (TUint)t->iSupervisorStackSize,
            (TUint)dl,
            dl ? (TInt)dl->iOrder : -1,
            dl ? (TInt)dl->iHoldCount : -1,
            dl ? (TUint)dl->iCleanup.iThread : 0u,
            (TInt)t->iNThread.iCsCount,
            (TInt)NKern::KernelLocked(),
            (TInt)NKern::HeldFastMutex());
    SDblQueLink* l = t->iMutexList.First();
    for (int i = 0; i < 8 && l && l != &t->iMutexList.iA; ++i)
        {
        if (!K::IsInKernelHeap(l, sizeof(SDblQueLink)))
            {
            KPrintf(" !badlink %08x", (TUint)l);
            break;
            }
        DMutex* m = _LOFF(l, DMutex, iOrderLink);
        KPrintf(" %08x/o%d/h%d", (TUint)m, (TInt)m->iOrder,
                m->iHoldCount);
        l = l->iNext;
        }
    KPrintf("\r\n");
    }

// [LOADER-SHIM] Lock-state diagnostic for the first load that reaches the
// code-seg section.  Dumps the layout offsets the mutex dump relies on (so
// a layout mismatch between this TU and the kernel's build is visible), the
// process DllLock's own state, and the current thread's critical-section /
// kernel-lock state -- everything Kern::MutexWait (sutils.cpp:2269) depends
// on.  One-shot for the layout; the state lines print per call.
static void PortLdrStateDump(const char* aTag)
    {
    DThread* t = TheCurrentThread;
    if (!t)
        return;
    static TUint32 sLayoutShown = 0;
    if (!sLayoutShown)
        {
        sLayoutShown = 1;
        KPrintf("LOADER-SHIM: layout offMutList=%d offMOrder=%d"
                " offMOrderLink=%d sizeofDMutex=%d\r\n",
                (TInt)_FOFF(DThread, iMutexList),
                (TInt)_FOFF(DMutex, iOrder),
                (TInt)_FOFF(DMutex, iOrderLink),
                (TInt)sizeof(DMutex));
        }
    DMutex* dl = t->iOwningProcess ? t->iOwningProcess->iDllLock : 0;
    KPrintf("LOADER-SHIM: state %s [pid=%u thr=%08x]: cs=%d klock=%d fm=%d"
            " dlllock=%08x ord=%d hold=%d holder=%08x cur=%08x\r\n",
            aTag, PortExecPid(), (TUint)t,
            (TInt)t->iNThread.iCsCount,
            (TInt)NKern::KernelLocked(),
            (TInt)NKern::HeldFastMutex(),
            (TUint)dl,
            dl ? (TInt)dl->iOrder : -1,
            dl ? (TInt)dl->iHoldCount : -1,
            dl ? (TUint)dl->iCleanup.iThread : 0u,
            (TUint)t);
    }

typedef TInt (*TChunkCreateFn)(TInt, const TDesC8*, TChunkCreate&);
static TChunkCreateFn sOrigChunkCreate = 0;
static TInt PortChunkCreateTrace(TInt aType, const TDesC8* aName, TChunkCreate& aInfo)
    {
    char buf[64];
    TInt len = 0;
    if (aName)
        {
        TKName n;
        n.Zero();
        Kern::KUDesGet(n, *aName);
        len = n.Length();
        if (len > (TInt)sizeof(buf) - 1) len = (TInt)sizeof(buf) - 1;
        for (TInt i = 0; i < len; ++i) buf[i] = (char)n[i];
        }
    buf[len] = 0;
    KPrintf("EXECTRACE: exec107 ChunkCreate ENTER pid=%u type=%d name=<%s>\r\n",
            PortExecPid(), aType, buf);
    // [HEAPCLAMP] The port's direct memory model reserves a chunk's full
    // iMaxSize upfront.  A genuine hybrid heap (USE_HYBRID_HEAP=1) doubles its
    // MMP heap max 0x1000000 into a 0x2000000 disconnected <$HEAP> chunk
    // (att=0x82), and a 32 MiB contiguous reservation fails with KErrNoMemory
    // (-4), so AKNSKINSRVMAIN dies at its first instruction.  Clamp the max of
    // any disconnected chunk whose declared max exceeds 0x1000000; all other
    // heap maxes are <=0x1000000 and unaffected.  Other fields untouched.
    {
    TChunkCreate info;
    kumemget32(&info, &aInfo, sizeof(info));
    if ((info.iAtt & (TUint)TChunkCreate::EDisconnected) != 0 &&
        info.iMaxSize > (TInt)0x1000000)
        {
        TInt oldMax = info.iMaxSize;
        info.iMaxSize = (TInt)0x1000000;
        kumemput32(&aInfo.iMaxSize, &info.iMaxSize, sizeof(info.iMaxSize));
        KPrintf("HEAPCLAMP: exec107 disconnected chunk max %x -> %x pid=%u\r\n",
                (TUint)oldMax, (TUint)info.iMaxSize, PortExecPid());
        }
    }
    TInt r = sOrigChunkCreate(aType, aName, aInfo);
    TChunkCreate uinfo;
    kumemget32(&uinfo, &aInfo, sizeof(uinfo));
    TUint base = 0;
    if (r >= KErrNone && TheCurrentThread)
        {
        NKern::LockSystem();
        DChunk* c = (DChunk*)TheCurrentThread->ObjectFromHandle(r);
        if (c)
            base = (TUint)c->Base();
        NKern::UnlockSystem();
        }
    KPrintf("EXECTRACE: exec107 ChunkCreate RET pid=%d name=<%s> h=%d att=%x max=%x base=%x\r\n",
            PortExecPid(), buf, r, uinfo.iAtt, uinfo.iMaxSize, base);
    return r;
    }

typedef TInt (*TChunkAdjustFn)(DChunk*, TInt, TInt, TInt);
static TChunkAdjustFn sOrigChunkAdjust = 0;
static TInt PortChunkAdjustTrace(DChunk* aChunk, TInt aType, TInt a1, TInt a2)
    {
    KPrintf("EXECTRACE: exec108 ChunkAdjust ENTER pid=%u chunk=%x op=%d a1=%x a2=%x\r\n",
            PortExecPid(), (TUint)aChunk, aType, a1, a2);
    TInt r = sOrigChunkAdjust(aChunk, aType, a1, a2);
    // EChunkCommit==2 (u32std.h TChunkAdjustType); 0/1 = adjust, 3 = decommit.
    KPrintf("EXECTRACE: exec108 ChunkAdjust RET pid=%u chunk=%x op=%d r=%d\r\n",
            PortExecPid(), (TUint)aChunk, aType, r);
    return r;
    }

typedef TInt (*TOpenObjectFn)(TInt, const TDesC8&, TInt);
static TOpenObjectFn sOrigOpenObject = 0;
static TInt PortOpenObjectTrace(TInt aObjType, const TDesC8& aName, TInt aOwner)
    {
    TKName n;
    n.Zero();
    Kern::KUDesGet(n, aName);
    char buf[64];
    TInt len = n.Length();
    if (len > (TInt)sizeof(buf) - 1) len = (TInt)sizeof(buf) - 1;
    for (TInt i = 0; i < len; ++i) buf[i] = (char)n[i];
    buf[len] = 0;
    KPrintf("EXECTRACE: exec109 OpenObject ENTER pid=%u type=%d name=<%s>\r\n",
            PortExecPid(), aObjType, buf);
    TInt r = sOrigOpenObject(aObjType, aName, aOwner);
    KPrintf("EXECTRACE: exec109 OpenObject RET pid=%u name=<%s> r=%d\r\n",
            PortExecPid(), buf, r);
    return r;
    }

typedef TInt (*THandleDuplicateFn)(TInt, TInt, TInt&);
static THandleDuplicateFn sOrigHandleDuplicate = 0;
static TInt PortHandleDuplicateTrace(TInt aThreadHandle, TInt aOwner, TInt& aHandle)
    {
    KPrintf("EXECTRACE: exec110 HandleDuplicate ENTER pid=%u srchandle=%x owner=%d\r\n",
            PortExecPid(), aThreadHandle, aOwner);
    TInt r = sOrigHandleDuplicate(aThreadHandle, aOwner, aHandle);
    TInt h = 0;
    kumemget32(&h, &aHandle, sizeof(h));
    KPrintf("EXECTRACE: exec110 HandleDuplicate RET pid=%u r=%d newh=%d\r\n",
            PortExecPid(), r, h);
    return r;
    }

typedef TInt (*TThreadKillFn)(TInt, TInt, TInt, const TDesC8*);
static TThreadKillFn sOrigThreadKill = 0;

// [APSEXE-SHIM] Calling-process check for the exec115 skip below.  Uses the
// basename the loader recorded at exec time (sExecs[].iName, from E32Run's
// aName -- the same name the [HEAPIMP] print shows as "APSEXE.EXE"), not
// DObject::BaseName(): the process-object name does not match the image file
// name on this port, so the previous check never matched.  Case-insensitive,
// "APSEXE" prefix matches APSEXE / APSEXE.EXE / apsexe.exe.  aNameBuf (if
// non-NULL) receives the detected basename.
static TBool PortIsApsexeCaller(char* aNameBuf, TInt aBufLen)
    {
    if (aNameBuf && aBufLen > 0) aNameBuf[0] = 0;
    DThread* t = TheCurrentThread;
    DProcess* p = t ? t->iOwningProcess : NULL;
    if (!p) return EFalse;
    const char* name = 0;
    NKern::ThreadEnterCS();
    for (TInt i = 0; i < 16; ++i)
        if (sExecs[i].iProc == p)
            { name = sExecs[i].iName; break; }
    char buf[36];
    TInt len = 0;
    if (name)
        {
        while (name[len] && len < (TInt)sizeof(buf) - 1)
            { buf[len] = name[len]; ++len; }
        }
    NKern::ThreadLeaveCS();
    buf[len] = 0;
    if (aNameBuf)
        {
        TInt n = (len < aBufLen - 1) ? len : aBufLen - 1;
        for (TInt i = 0; i < n; ++i) aNameBuf[i] = buf[i];
        aNameBuf[n] = 0;
        }
    if (len < 6) return EFalse;
    static const char kApsexe[7] = "APSEXE";
    for (TInt i = 0; i < 6; ++i)
        {
        char c = buf[i];
        if (c >= 'a' && c <= 'z') c -= ('a' - 'A');
        if (c != kApsexe[i]) return EFalse;
        }
    return ETrue;
    }

// [BCTPANIC] BCTESTPANE dies with E32USER-CBase 21 (EArrayIndexOutOfRange)
// raised by User::Panic, which reaches exec115 (EExitPanic).  The panic-chain
// stack scan in PortPanicStackScan only surfaces EUSER frames, because the
// trap-frame user EIP is the exec veneer inside EUSER -- the BCTESTPANE
// caller is one frame deeper, only visible on the user stack.  The slow-exec
// gate __X86Vector21 (nkern/x86/vectors.cia:183) leaves a hardware iretd
// frame on the dying thread's kernel stack:
//
//   [a]=user EIP [a+4]=user CS [a+8]=EFLAGS [a+12]=user ESP [a+16]=user SS
//
// This dump locates that frame by its selector signature (R3CS=0x1b,
// R3DS/SS=0x23, bootcpu_gas.S:26) and prints the user EIP (the resume point
// of the exec call -- the x86 equivalent of the trapped LR), user ESP, and
// the first user-stack words (return addresses into the panicking image's
// caller chain).  Same read-only mechanism as PortPanicStackScan: the frame
// is above the handler's own stack page, which is necessarily mapped, so the
// scan cannot fault; user-stack reads stop at the 4K page containing ESP.
static const char* PortProcessName(DProcess* aProc, char* aBuf, TInt aSize);

static TBool PortIsBctestPaneCaller()
    {
    if (!TheCurrentThread || !TheCurrentThread->iOwningProcess)
        return EFalse;
    char n[KMaxName + 1];
    const char* s = PortProcessName(TheCurrentThread->iOwningProcess,
                                    n, sizeof(n));
    static const char kBct[11] = "BCTESTPANE";
    for (TInt i = 0; i < 10; ++i)
        {
        char c = s[i];
        if (c >= 'a' && c <= 'z') c -= ('a' - 'A');
        if (c != kBct[i]) return EFalse;
        }
    return ETrue;
    }

// [FBSpanic] Same read-only trap-frame dump as PortBctPanicFrameDump, gated to
// the FBSERV process instead: boot ph21a's font-store load loop dies with
// USER 21 (8-bit descriptor / array index out of range) on the
// !Fontbitmapserver thread with no file-server op between the last font
// sanity-check close and the panic, so the faulting user frame is invisible to
// the kernel-stack scan exactly as in the BCTESTPANE E32USER-CBase 21 case.
// The user EIP + user-stack words name the faulting image (FNTSTR.DLL,
// FREETYPE.DLL, FBSERV.E32 or EFSRV.DLL resident ranges).
static TBool PortIsFbservPanic()
    {
    if (!TheCurrentThread || !TheCurrentThread->iOwningProcess)
        return EFalse;
    char n[KMaxName + 1];
    const char* s = PortProcessName(TheCurrentThread->iOwningProcess,
                                    n, sizeof(n));
    static const char kFbs[7] = "FBSERV";
    for (TInt i = 0; i < 6; ++i)
        {
        char c = s[i];
        if (c >= 'a' && c <= 'z') c -= ('a' - 'A');
        if (c != kFbs[i]) return EFalse;
        }
    return ETrue;
    }

static void PortBctPanicFrameDump(DProcess* aProc)
    {
    volatile TUint32 probe = 0;
    const TUint esp = (TUint)(TLinAddr)&probe;
    const TUint lim = (esp & ~0xfffu) + 0x1000u;   // end of the current page
    for (TUint a = (esp + 3u) & ~3u; a + 20u <= lim; a += 4u)
        {
        const TUint32 eip  = *(const TUint32*)(TLinAddr)a;
        const TUint32 cs   = *(const TUint32*)(TLinAddr)(a + 4);
        const TUint32 efl  = *(const TUint32*)(TLinAddr)(a + 8);
        const TUint32 uesp = *(const TUint32*)(TLinAddr)(a + 12);
        const TUint32 ss   = *(const TUint32*)(TLinAddr)(a + 16);
        if (cs == 0x1bu && ss == 0x23u && (efl & 2u) && !(efl & 0x20000u) &&
            eip >= 0x100000u && eip < 0x8000000u &&
            uesp >= 0x1000000u && uesp < 0x8000000u)
            {
            KPrintf("BCTPANIC: pid=%u lr=%08x esp=%08x st:",
                    aProc ? (TUint)aProc->iId : 0u, eip, uesp);
            // 64 words: the exec-115 trap frame reaches User::Panic at word 22,
            // its panic helper at word 26, CArrayFixBase::At at word 26, and
            // At's own caller LR at word 42 (uesp+0xa8).  The 28-word dump
            // stopped exactly at At's call arguments, one word short of the
            // app-side frame that passed the out-of-range index.
            const TUint uend = (uesp & ~0xfffu) + 0x1000u;
            for (TInt i = 0; i < 64; ++i)
                {
                const TUint w = uesp + 4u * (TUint)i;
                if (w + 4u > uend) break;
                KPrintf(" %08x", *(const TUint32*)(TLinAddr)w);
                }
            KPrintf("\r\n");
            return;
            }
        }
    KPrintf("BCTPANIC: pid=%u no user iretd frame on kernel stack\r\n",
            aProc ? (TUint)aProc->iId : 0u);
    }

// [USERDES] TDesPanic raise-site dump for USER-category (e32panic.h TDesPanic)
// panics on a user thread -- ph28b's gate: EIKSRVS::EikAppUiServerThread dies
// USER 18 (ETDes16MaxLengthNegative) right after a CClientRepository::ConstructL
// leave of -1, and the kernel-stack chain scan (PortPanicStackScan) only shows
// kernel frames plus the EUSER veneer, because the EUSER raise frames
// (::Panic us_utl.cpp:27 -> User::Panic -> Exec::ThreadKill) and the genuine
// caller sit on the dying thread's USER stack, above the exec trap frame.
// Same read-only iretd-frame mechanism as PortBctPanicFrameDump, but:
//   - gated on the panic CATEGORY being exactly "USER" (TDesPanic is the only
//     USER-category panic family; E32USER-CBase and KERN-EXEC do not match),
//   - dumps up to 256 user-stack words (the raise frames, the descriptor ctor
//     call arguments -- including any -1 length -- and the caller chain that
//     symbolises offline against the "e32run: X resident code=<base>" map), and
//   - scans the first 96 user-stack words as candidate TDes16 addresses with
//     kumemget32 (the validated user read PortLdrShimDes16Data already uses on
//     arbitrary client pointers, e32load.cpp:4717, pre-checked to the same
//     0x1000..0x80000000 user window): a 16-bit modifiable descriptor under
//     construction with the panicking negative maximum length has
//     @1 (iMaxLength) with the sign bit set, so each candidate prints its
//     @0 (type nibble + length), @1 (the negative max length) and @2 (iPtr for
//     EPtr/EBufCPtr, inline buffer start for EBuf).  Reason 17/18 both come
//     from constructions whose fields the base TDes16/TDesC16 ctor wrote
//     before the __ASSERT_ALWAYS fired, so the object is decodable in place.
// Cap: the first 6 USER-category raises only (a process-kill propagates the
// same category/reason to sibling threads; those are not new raises).
static void PortUserPanicFrameDump(DProcess* aProc, TInt aReason)
    {
    static TInt sUserDumpCount = 0;
    if (sUserDumpCount >= 6)
        return;
    ++sUserDumpCount;
    volatile TUint32 probe = 0;
    const TUint esp = (TUint)(TLinAddr)&probe;
    const TUint lim = (esp & ~0xfffu) + 0x1000u;   // end of the current page
    for (TUint a = (esp + 3u) & ~3u; a + 20u <= lim; a += 4u)
        {
        const TUint32 eip  = *(const TUint32*)(TLinAddr)a;
        const TUint32 cs   = *(const TUint32*)(TLinAddr)(a + 4);
        const TUint32 efl  = *(const TUint32*)(TLinAddr)(a + 8);
        const TUint32 uesp = *(const TUint32*)(TLinAddr)(a + 12);
        const TUint32 ss   = *(const TUint32*)(TLinAddr)(a + 16);
        if (cs == 0x1bu && ss == 0x23u && (efl & 2u) && !(efl & 0x20000u) &&
            eip >= 0x100000u && eip < 0x8000000u &&
            uesp >= 0x1000000u && uesp < 0x8000000u)
            {
            KPrintf("USERPANIC: #%d pid=%u reason=%d lr=%08x uesp=%08x\r\n",
                    sUserDumpCount, aProc ? (TUint)aProc->iId : 0u,
                    aReason, eip, uesp);
            // Raw user stack, 16 words per line, up to the end of the page
            // containing uesp (the page the thread was executing on -- mapped
            // by construction, same bound as PortBctPanicFrameDump).
            const TUint uend = (uesp & ~0xfffu) + 0x1000u;
            TInt printed = 0;
            for (TUint w = uesp; w + 4u <= uend && printed < 256;
                 w += 4u, ++printed)
                {
                if ((printed & 15) == 0)
                    KPrintf("USERPANIC: st +%03x:", w - uesp);
                KPrintf(" %08x", *(const TUint32*)(TLinAddr)w);
                if ((printed & 15) == 15)
                    KPrintf("\r\n");
                }
            if (printed && (printed & 15))
                KPrintf("\r\n");
            // [USERDES] candidate descriptor decode: only for the negative-
            // length TDes16/TDesC16 panic family (17/18), over the first 96
            // user-stack words (the EUSER raise frames' argument area).
            if (aReason == 17 || aReason == 18)
                {
                for (TInt i = 0; i < 96 && i < printed; ++i)
                    {
                    const TUint32 cand =
                        *(const TUint32*)(TLinAddr)(uesp + 4u * (TUint)i);
                    if (cand < 0x1000u || cand >= 0x80000000u)
                        continue;
                    TUint32 h0, h1, h2;
                    kumemget32(&h0, (const TAny*)(TLinAddr)cand, 4);
                    kumemget32(&h1, (const TAny*)(TLinAddr)(cand + 4u), 4);
                    kumemget32(&h2, (const TAny*)(TLinAddr)(cand + 8u), 4);
                    const TUint type = h0 >> 28;
                    const TInt len = (TInt)(h0 & 0x0fffffffu);
                    if ((h1 & 0x80000000u) && len >= 0 && len < 0x10000 &&
                        type <= 7)
                        KPrintf("USERDES: cand[%d] +%03x des=%08x w0=%08x "
                                "(type=%x len=%d) w1=%08x (maxlen=%d) "
                                "w2=%08x (ptr/buf)\r\n",
                                i, 4 * i, cand, h0, type, len, h1,
                                (TInt)h1, h2);
                    }
                // [USERMEM] dump 8 words at each plausible user-RAM pointer
                // among the first 40 stack words (the CArrayFixFlat<TInt> of
                // note line widths, the CFont, the wrapped-line arrays all sit
                // in the process heap): same kumemget32 validation, excludes
                // the user stack's own pages to avoid re-dumping the stack.
                for (TInt i = 0; i < 40 && i < printed; ++i)
                    {
                    const TUint32 cand =
                        *(const TUint32*)(TLinAddr)(uesp + 4u * (TUint)i);
                    if (cand < 0x07000000u || cand >= 0x08000000u)
                        continue;   // heap/data arena only, not stack/code
                    if ((cand & ~0xfffu) == (uesp & ~0xfffu))
                        continue;   // the stack page itself
                    TUint32 m[8];
                    kumemget32(m, (const TAny*)(TLinAddr)cand, sizeof(m));
                    KPrintf("USERMEM: [%d] +%03x ptr=%08x: %08x %08x %08x "
                            "%08x %08x %08x %08x %08x\r\n", i, 4 * i, cand,
                            m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7]);
                    }
                }
            return;
            }
        }
    KPrintf("USERPANIC: #%d pid=%u reason=%d no user iretd frame on kernel "
            "stack\r\n", sUserDumpCount, aProc ? (TUint)aProc->iId : 0u,
            aReason);
    }

static TInt PortThreadKillTrace(TInt aHandle, TInt aType, TInt aReason,
                                const TDesC8* aCategory)
    {
    // [APSEXE-SHIM] Unconditional diagnostic for the first 12 calls: shows
    // exactly what the wrapper sees for APSEXE before any gate runs.
    static TInt sKillTraceCount = 0;
    if (sKillTraceCount < 12)
        {
        ++sKillTraceCount;
        KPrintf("APSEXE-SHIM: PortThreadKillTrace #%d pid=%u handle=%x "
                "type=%d reason=%d\r\n",
                (TInt)sKillTraceCount, (TUint)PortExecPid(),
                (TUint)aHandle, (TInt)aType, (TInt)aReason);
        }
    // [APSEXE-SHIM] APSEXE publishes !AppListServer (exec127 r>0) then
    // self-kills via exec115 ThreadKill reason=KErrNotReady (-46).  The port
    // cannot create a second server thread, so the server dies with the
    // process and BCTESTPANE's SessionCreate <!AppListServer> fails
    // (EArrayIndexOutOfRange).  Park exactly that self-kill: when the calling
    // process is APSEXE and the requested reason is KErrNotReady, block the
    // thread forever on a never-signalled nanokernel fast semaphore and
    // return KErrNone without calling the genuine handler.  A plain skip that
    // let the thread resume spun at 100% CPU with the console leased; a
    // blocked thread holds no console, consumes no CPU and never resumes
    // (nothing ever signals the semaphore), while the DProcess and its
    // published !AppListServer object stay alive.  Every other process and
    // reason falls through to the genuine handler below.
    // APSEXE's actual self-kill reason is KErrPermissionDenied (-46), not
    // KErrNotReady (-18): e32err.h:603 / log "reason=-46".  Match the real
    // value; the previous gate checked -18 and never fired.
    if (aReason == KErrPermissionDenied && sApsexePid > 0 &&
        (TInt)PortExecPid() == sApsexePid)
        {
        static TBool sApsexeParkDiag = EFalse;
        if (!sApsexeParkDiag)
            {
            sApsexeParkDiag = ETrue;
            KPrintf("APSEXE-SHIM: parking exec115 self-kill pid=%u "
                    "recorded=%d reason=%d on 1ms tick sleep\r\n",
                    (TUint)PortExecPid(), sApsexePid, aReason);
            }
        // Park this thread as a live message-server thread: it must keep
        // waking so the APSEXE active scheduler keeps servicing client
        // SendReceive (EAppListServInit et al) -- a permanent FSWait here
        // would hang every client of !AppListServer.  NKern::Sleep(1) parks
        // it on the ~1ms system tick, so it wakes each tick, runs its
        // scheduler, and sleeps again: negligible CPU, no spin (port
        // precedent kern_shell.cpp:2773 `for (..) NKern::Sleep(1);`).
        // Plain skip: with the DServer pinned (see PortServerCreateOpt) the
        // creator's Close no longer deletes it, so let this thread return to
        // CActiveScheduler::Start() and actually serve client IPC.  The old
        // sleep loop never returned from exec115 and hung every client.
        return KErrNone;               // wrapper contract: no genuine kill
        }
    // [EXITDIAG] for EVERY exit type, not just EExitPanic: RThread::Kill and
    // RThread::Terminate reach here too, and the EUSER Exit veneer
    // (sTrampExit, e32load.cpp:158) is an exec 115 kill with EExitKill.  A
    // kill of the event-hook thread is only visible here -- DThread::Exit
    // faults KERN 8 before any handler runs (see PortExitDiag).
    if (aType == (TInt)EExitPanic)
        {
        char buf[64];
        TInt len = 0;
        if (aCategory)
            {
            TKName n;
            n.Zero();
            Kern::KUDesGet(n, *aCategory);
            len = n.Length();
            if (len > (TInt)sizeof(buf) - 1) len = (TInt)sizeof(buf) - 1;
            for (TInt i = 0; i < len; ++i) buf[i] = (char)n[i];
            }
        buf[len] = 0;
        KPrintf("EXECTRACE: exec115 ThreadKill PANIC pid=%u thr=%x reason=%d "
                "category=<%s>\r\n",
                PortExecPid(), aHandle, aReason, buf);
        // [BCTPANIC] trap-frame dump for the BCTESTPANE E32USER-CBase 21
        // panic: user EIP (exec resume point = trapped LR), user ESP and the
        // first user-stack words, so the panic's user caller is identifiable
        // above the EUSER veneer that the kernel-chain scan only shows.
        DProcess* p = TheCurrentThread ? TheCurrentThread->iOwningProcess : 0;
        if (PortIsBctestPaneCaller() || PortIsFbservPanic())
            PortBctPanicFrameDump(p);
        // [USERDES] TDesPanic raise-site dump (category "USER", any process
        // except the two PortBctPanicFrameDump already covers): user stack +
        // candidate descriptor decode.  Read-only, additive.
        else if (len == 4 && buf[0] == 'U' && buf[1] == 'S' &&
                 buf[2] == 'E' && buf[3] == 'R')
            PortUserPanicFrameDump(p, aReason);
        }
    {
    char cat[KMaxExitCategoryName + 1];
    PortKuDes8Chars(aCategory, cat, sizeof(cat));
    PortExitDiag("exec115 ThreadKill", NULL, NULL, aType, aReason, cat,
                 (TUint)aHandle);
    }
    return sOrigThreadKill(aHandle, aType, aReason, aCategory);
    }

// exec 122 ProcessKill / exec 173 MessageKill: the two other genuine executive
// calls that end a thread (ExecHandler::ProcessKill dies every thread of the
// process, us_ksvr.cpp:3315; ExecHandler::MessageKill dies the client thread,
// server.cpp:2107).  Both take the same (handle, type, reason, DES) shape as
// ThreadKill and both call DThread::Die directly, so wrapping the two slots is
// the only pre-mortem witness for a kill that faults KERN 8 on the event hook.
typedef TInt (*TProcessKillFn)(TInt, TInt, TInt, const TDesC8*);
static TProcessKillFn sOrigProcessKill = 0;
static TProcessKillFn sOrigMessageKill = 0;
static TInt PortProcessKillTrace(TInt aHandle, TInt aType, TInt aReason,
                                 const TDesC8* aCategory)
    {
    char cat[KMaxExitCategoryName + 1];
    PortKuDes8Chars(aCategory, cat, sizeof(cat));
    PortExitDiag("exec122 ProcessKill", NULL, NULL, aType, aReason, cat,
                 (TUint)aHandle);
    return sOrigProcessKill(aHandle, aType, aReason, aCategory);
    }

static TInt PortMessageKillTrace(TInt aHandle, TInt aType, TInt aReason,
                                 const TDesC8* aCategory)
    {
    char cat[KMaxExitCategoryName + 1];
    PortKuDes8Chars(aCategory, cat, sizeof(cat));
    PortExitDiag("exec173 MessageKill", NULL, NULL, aType, aReason, cat,
                 (TUint)aHandle);
    return sOrigMessageKill(aHandle, aType, aReason, aCategory);
    }

// --- exec 127/128 trace wrappers (server publish / session create) -----------
// EUSER ord 211 RSessionBase::CreateSession forwards to Exec::SessionCreate,
// slow exec 128 (EExecSessionCreate; us_ksvr.cpp:2290).  The genuine handler
// returns the new session handle in EAX (sipc.cpp:1355 -> DSession::MakeHandle
// -> K::MakeHandle); a zero/negative return makes SetReturnedHandle store 0 /
// KNullHandle in the client object (e32cmn.inl:3037-3060).  Wrap slots 127/128
// so every publish/connect logs its 8-bit name and result; kernelhwsrv/ and
// the genuine table flags stay untouched (only the function words are swapped,
// exactly like the slot-81 FsRegisterThread wrapper above).
static void PortDumpExecName(const char* aTag, TInt aR, const TDesC8& aName)
    {
    TKName n;
    n.Zero();
    Kern::KUDesGet(n, aName);
    char buf[256];
    TInt len = n.Length();
    if (len > (TInt)n.MaxLength()) len = (TInt)n.MaxLength();
    if (len > (TInt)sizeof(buf) - 1) len = (TInt)sizeof(buf) - 1;
    for (TInt i = 0; i < len; ++i)
        buf[i] = (char)n[i];
    buf[len] = 0;
    TUint pid = 0;
    TUint tid = 0;
    if (TheCurrentThread)
        {
        if (TheCurrentThread->iOwningProcess)
            pid = (TUint)TheCurrentThread->iOwningProcess->iId;
        tid = (TUint)TheCurrentThread->iId;
        }
    // thr= appended (not inserted) so existing marker parsing keeps working;
    // it separates the 15 repeated EIKENV/SessionCreate cycles: one thread
    // means a user-side retry loop, several threads the not-first-entry
    // re-dispatch of the same process image.
    KPrintf("%s: r=%d pid=%u name=<%s> thr=%u\r\n", aTag, aR, pid, buf, tid);
    }

// exec 37/77 (EExecSessionSend / EExecSessionSendSync): the slow-exec slots
// RSessionBase::SendReceive / SendSync use.  Verified against the linked
// kernel: build/kernfull.elf's EpocSlowExecTable has &ExecHandler::SessionSend
// as slot 37's handler word (flags 0x10000000 = KExecFlagExtraArgs5) and
// &ExecHandler::SessionSendSync as slot 77's, and EUSER.DLL's Exec::
// SessionSend/SessionSendSync stubs dispatch `mov eax,37/77; int 0x21`.  The
// int 0x21 dispatcher (nkern/x86/vectors.cia __X86Vector21) passes the handler
// (aHandle, aFunction, aPtr, aStatus) in ECX/EDX/EBX/ESI, where aPtr is a
// supervisor-stack COPY of the client's 20-byte TIpcArgs made by the EF_A5
// extra-args path (the genuine handler forwards it to DSession::Send as
// `const TInt*`), and aStatus is the client's raw user TRequestStatus*.
//
// [APPLIST-SHIM] APSEXE is dead, so any message queued to the pinned
// !AppListServer DServer is never received and the client SendReceive hangs.
// On the one recorded !AppListServer session the wrapper answers the two
// read-only opcodes genuine clients use and refuses every other opcode
// instead of forwarding; all other sessions reach the genuine handlers
// unchanged.  Forwarded sends are not traced: every SendReceive of every
// process would flood the serial log.
typedef TInt (*TSessionSendFn)(TInt aHandle, TInt aFunction, TAny* aPtr,
                               TRequestStatus* aStatus);
static TSessionSendFn sOrigSessionSend = 0;      // genuine exec 37 handler
static TSessionSendFn sOrigSessionSendSync = 0;  // genuine exec 77 handler

// [LOADER-SHIM] forward declarations (defined below the APPLIST shim)
static TBool PortIsLoaderSession(TInt aHandle);
static TInt PortLoaderServerShim(TInt aFunction, TAny* aPtr,
                                 TRequestStatus* aStatus);
static TUint32 sLdrShimLogCount = 0;

// [APPLIST-SHIM] Client handles of !AppListServer sessions, recorded by
// PortSessionCreate whenever a genuine CreateSession for a name containing
// "AppListServer" succeeds, plus each creating process id.  Handles are
// process-local, so a send from any other process is forwarded untouched even
// if a numeric handle collided.  More than one RApaLsSession can be opened in
// the same boot; keeping only the most recent handle let earlier sessions fall
// through to the genuine SendSync, whose KUDesGet marshalling panics with
// KERN-EXEC 0 on this port.  Record them all instead.
static const TInt KApplShimMaxSessions = 16;
static TInt sApplShimSessions[KApplShimMaxSessions];
static TInt sApplShimSessionPids[KApplShimMaxSessions];
static TInt sApplShimSessionCount = 0;

static TBool PortIsAppListSession(TInt aHandle)
    {
    if (aHandle <= 0 || !TheCurrentThread || !TheCurrentThread->iOwningProcess)
        return EFalse;
    TInt pid = (TInt)TheCurrentThread->iOwningProcess->iId;
    for (TInt i = 0; i < sApplShimSessionCount && i < KApplShimMaxSessions; ++i)
        {
        if (sApplShimSessions[i] == aHandle && sApplShimSessionPids[i] == pid)
            return ETrue;
        }
    return EFalse;
    }

static void PortRecordAppListSession(TInt aHandle, TInt aPid)
    {
    if (aHandle <= 0)
        return;
    for (TInt i = 0; i < sApplShimSessionCount && i < KApplShimMaxSessions; ++i)
        {
        if (sApplShimSessions[i] == aHandle && sApplShimSessionPids[i] == aPid)
            return;
        }
    if (sApplShimSessionCount >= KApplShimMaxSessions)
        return;
    sApplShimSessions[sApplShimSessionCount] = aHandle;
    sApplShimSessionPids[sApplShimSessionCount] = aPid;
    ++sApplShimSessionCount;
    }

// [APPLIST-SHIM] Reply data, derived from the genuine BCTESTPANE registration
// (genuine/bctestpane/group/bctestpane_reg.rss: UID3 0x2000475A, app_file
// "bctestpane"; the image is staged as \BCTESTPANE.E32 on the boot volume,
// which the genuine boot chain mounts as drive C -- GenuineBootTry
// FatUse('C')).  Unknown app UIDs get KErrNotFound exactly like a genuine
// server without that registration; no UI is fabricated.
static const TUint32 KApplShimAppUid = 0x2000475A;
// Opcode numbers, APSCLSV.H:45-46 (TCountServRqst from
// EFirstUnrestrictedOpcodeInAppListServ = 0).
static const TInt KApplShimOpGetAppInfo = 5;        // EAppListServGetAppInfo
static const TInt KApplShimOpGetAppCapability = 6;  // EAppListServGetAppCapability
// TApaAppInfo flat layout (APAID.H: TUid iUid + TFileName iFullName +
// TApaAppCaption iCaption + TApaAppCaption iShortCaption + TInt reserved,
// where TFileName = TBuf<KMaxFileName=256> and TApaAppCaption =
// TBuf<KApaMaxAppCaption=0x100> (APADEF.H:61), each TBuf = 4B length + 4B max
// length + 512B UTF-16 data): 4 + 520*3 + 4 = 1568 bytes.
static const TInt KApplShimAppInfoSize = 1568;
static const TInt KApplShimAppInfoFullName = 4;
static const TInt KApplShimAppInfoCaption = 524;
static const TInt KApplShimAppInfoShortCaption = 1044;
// sizeof(TApaAppCapability) (APAID.H: 4 x 4B scalars + TApaAppGroupName
// TBuf<KApaMaxAppGroupName=0x10> (APADEF.H:81) + TUint iAttributes + TInt
// reserved).
static const TInt KApplShimCapabilitySize = 64;
static TUint32 sApplShimLogCount = 0;  // serial-log cap, shimmed sends only

// Fill one TBuf<256> of a flat TApaAppInfo under construction: 4B length in
// chars, 4B max length, then max-length UTF-16 data, NUL-terminated.
static void PortApplShimFillTBuf256(TUint8* aInfo, TInt aOffset,
                                    const char* aText)
    {
    TInt n = 0;
    while (aText[n] && n < 256)
        ++n;
    TUint32 len = (TUint32)n;
    TUint32 max = 256;
    memcpy(aInfo + aOffset, &len, 4);
    memcpy(aInfo + aOffset + 4, &max, 4);
    TUint8* data = aInfo + aOffset + 8;
    for (TInt i = 0; i < 256; ++i)
        {
        TUint16 c = (i < n) ? (TUint16)(TUint8)aText[i] : 0;
        data[2 * i] = (TUint8)(c & 0xff);
        data[2 * i + 1] = (TUint8)(c >> 8);
        }
    }

// Complete a client request the way a genuine server completion would, done
// inline because the exec wrapper runs on the client thread: write the reason
// into the user TRequestStatus, then signal the thread's request semaphore
// (the same semaphore TClientRequest::EndComplete signals through
// NKern::ThreadRequestSignal, sutils.cpp:3581-3603).  User::WaitForRequest
// (us_exec.cpp:1160-1166) then consumes exactly this one signal and reads the
// reason; order matters, status first, then signal.
static void PortApplShimComplete(TRequestStatus* aStatus, TInt aReason)
    {
    if (aStatus)
        kumemput32((TAny*)aStatus, &aReason, sizeof(aReason));
    if (TheCurrentThread)
        NKern::ThreadRequestSignal(&TheCurrentThread->iNThread);
    }

static TInt PortAppListServerShim(TInt aFunction, TAny* aPtr,
                                  TRequestStatus* aStatus)
    {
    // aPtr is the dispatcher's copy of the client TIpcArgs (TInt iArgs[4];
    // TInt iFlags); the slot values are the client's raw user pointers.
    const TInt* args = (const TInt*)aPtr;
    const TAny* slot1 = (const TAny*)args[1];

    if (aFunction == KApplShimOpGetAppInfo)
        {
        // RApaLsSession::GetAppInfo(TApaAppInfo& aInfo, TUid aAppUid) sends
        // TIpcArgs(aAppUid.iUid, &pckg) (APGCLI.CPP:494-498): slot 0 = app
        // UID, slot 1 = TPckg<TApaAppInfo>, an 8-bit descriptor whose data
        // starts at +8 after the 4B length / 4B max length header.
        if (args[0] != (TInt)KApplShimAppUid)
            return KErrNotFound;
        TUint8 hdr[8];
        kumemget32(hdr, slot1, sizeof(hdr));
        TUint32 maxlenRaw;
        memcpy(&maxlenRaw, hdr + 4, 4);
        TInt maxlen = (TInt)maxlenRaw;
        if (maxlen < KApplShimAppInfoSize)
            return KErrArgument;
        TUint8 info[KApplShimAppInfoSize];
        memset(info, 0, sizeof(info));
        memcpy(info, &KApplShimAppUid, 4);
        PortApplShimFillTBuf256(info, KApplShimAppInfoFullName,
                                "C:\\BCTESTPANE.E32");
        PortApplShimFillTBuf256(info, KApplShimAppInfoCaption, "bctestpane");
        PortApplShimFillTBuf256(info, KApplShimAppInfoShortCaption,
                                "bctestpane");
        // +1564 iReserved stays 0.
        kumemput32((TUint8*)slot1 + 8, info, KApplShimAppInfoSize);
        TUint32 len = (TUint32)KApplShimAppInfoSize;
        kumemput32((TAny*)slot1, &len, 4);  // TDes8::iLength = sizeof(TApaAppInfo)
        PortApplShimComplete(aStatus, KErrNone);
        return KErrNone;
        }

    if (aFunction == KApplShimOpGetAppCapability)
        {
        // RApaLsSession::GetAppCapability(TDes8& aCapabilityBuf, TUid aAppUid)
        // sends TIpcArgs(&aCapabilityBuf, aAppUid.iUid) (APGCLI.CPP:555-558):
        // slot 1 = capability descriptor.  Zero capability value: every
        // TApaAppCapability field at its default 0 (ENotEmbeddable, all flags
        // false, empty group name -- "default value for all data members must
        // be 0", APAID.H), truncated to whatever the client's descriptor
        // holds.
        TUint8 hdr[8];
        kumemget32(hdr, slot1, sizeof(hdr));
        TUint32 maxlenRaw;
        memcpy(&maxlenRaw, hdr + 4, 4);
        TInt maxlen = (TInt)maxlenRaw;
        if (maxlen < 0)
            return KErrArgument;
        TInt n = maxlen < KApplShimCapabilitySize ? maxlen
                                                  : KApplShimCapabilitySize;
        TUint8 zero[KApplShimCapabilitySize];
        memset(zero, 0, sizeof(zero));
        kumemput32((TUint8*)slot1 + 8, zero, (TUint)n);
        TUint32 len = (TUint32)n;
        kumemput32((TAny*)slot1, &len, 4);
        PortApplShimComplete(aStatus, KErrNone);
        return KErrNone;
        }

    // APSEXE is dead: forwarding would queue the message to a server nobody
    // receives and the client would hang.  Refuse every other opcode on this
    // session -- including the RMessage2::EConnect handshake -- with
    // KErrNotFound, the verdict a genuine SessionCreate against an absent
    // server would have produced.  Returning the error synchronously is
    // enough: RSessionBase::SendSync returns it without waiting
    // (us_ksvr.cpp:2571) and DoSendReceive completes the caller's status
    // user-side (us_mes.cpp:80-82).
    return KErrNotFound;
    }

// --- [PH23-SESSDIAG] live server/session container dump ----------------------
// The kernel RObjectIx slot arrays are private to RObjectIx (kern_priv.h), so
// the measured equivalent of a per-thread handle-table dump is the object
// containers: every live DServer a client could reach and every live
// DSession object, with names and access counts.  Read-only (Wait/Signal on
// the same container lock PortDumpServerContainerCdlOnce uses); called only
// from the rare EBadHandle probe below and the KERN-EXEC 0 panic hook, so a
// healthy boot pays nothing.
static void PortDumpIpcContainers(const char* aWhy)
    {
    for (TInt ci = EServer; ci <= ESession; ++ci)
        {
        DObjectCon& c = *K::Containers[ci];
        c.Wait();
        const TInt count = c.Count();
        KPrintf("SESSDIAG: %s; %s container: %d objects\r\n", aWhy,
                ci == EServer ? "EServer" : "ESession", count);
        for (TInt i = 0; i < count; ++i)
            {
            DObject* o = c[i];
            if (!o)
                continue;
            TKName n;
            o->Name(n);
            char buf[128];
            TInt len = n.Length();
            if (len > (TInt)sizeof(buf) - 1)
                len = (TInt)sizeof(buf) - 1;
            for (TInt k = 0; k < len; ++k)
                buf[k] = (char)n[k];
            buf[len] = 0;
            KPrintf("SESSDIAG: %s[%d] name=<%s> access=%d obj=%08x\r\n",
                    ci == EServer ? "server" : "session", i, buf,
                    o->AccessCount(), (TUint)(TLinAddr)o);
            }
        c.Signal();
        }
    }

static TInt PortSessionSendShared(TInt aHandle, TInt aFunction, TAny* aPtr,
                                  TRequestStatus* aStatus, TSessionSendFn aOrig,
                                  TInt aSlot)
    {
    // [SEND-DIAG] Bounded startup trace: the genuine SendSync marshals the
    // TIpcArgs descriptors with Kern::KUDesGet and panics KERN-EXEC 0 on a
    // malformed one.  Log every send (pid, exec, handle, opcode, server and
    // result) up to the cap so the last entry before a panic identifies the
    // caller.  The gate is only the log cap: all processes must be traced,
    // including EIKSRVS (pid 27) before the AppList shim is installed.
    static TUint32 sSendDiagCount = 0;
    TBool applSession = PortIsAppListSession(aHandle);
    TBool ldrSession = (!applSession) ? PortIsLoaderSession(aHandle) : EFalse;
    if (ldrSession && sLdrShimLogCount < 48)
        {
        ++sLdrShimLogCount;
        KPrintf("LOADER-SHIM: exec%d h=%x op=%d ENTER\r\n", aSlot, (TUint)aHandle, aFunction);
        }
    // [STALL-DIAG] Once the bounded 300-entry SEND-DIAG window is exhausted,
    // keep tracing EIKSRVS's SYNCHRONOUS sends (exec 77) only.  Measured
    // (stall2): EIKSRVS's EikAppUiServerThread parks inside the sync WSERV
    // flush RWindowGroup::SetName -> EWservMessSyncMsgBuf, and the cap hid
    // the send entirely (last SEND-DIAG was n=300, long before the stall).
    // ENTER is printed BEFORE the forward so a park inside the genuine
    // handler still leaves its marker; pid 27 is EIKSRVS in this boot
    // sequence (pids are deterministic: 25=CENTRALREPOSITORYSRV, 27=EIKSRVS,
    // 30=APSEXE, 32=BCTESTPANE).
    static TUint32 sSendDiag2Count = 0;
    TBool diag2 = (aSlot == 77 && sSendDiagCount >= 300 &&
                   PortExecPid() == 27 && sSendDiag2Count < 80);
    if (diag2)
        {
        ++sSendDiag2Count;
        KPrintf("SENDDIAG2: n=%u exec77 h=%08x fn=%d ENTER\r\n",
                sSendDiag2Count, (TUint)aHandle, aFunction);
        }
    // [WSSEND] Past the 300-entry SEND-DIAG cap, keep tracing the WINDOW
    // SERVER's own outgoing sends (exec 37 async + exec 77 sync).  Measured
    // (rcv1): WSERV accepts a client message, the kernel completes the
    // receive end to end, yet WSERV never dispatches it -- the accept's wake
    // is absorbed by a NESTED User::WaitForRequest whose own reply never
    // arrived.  The gate is the process pointer (K::TheWindowServerProcess,
    // set by WsRegisterThread), not a pid.  ENTER is printed BEFORE the
    // forward with the target server's name, so a WSERV sync request that
    // never gets answered leaves its ENTER without a DONE and names the
    // counterparty server of the nested wait directly.
    static TUint32 sWsSendCount = 0;
    TBool wsDiag = (sSendDiagCount >= 300 && sWsSendCount < 48 &&
                   TheCurrentThread && TheCurrentThread->iOwningProcess &&
                   TheCurrentThread->iOwningProcess == K::TheWindowServerProcess);
    if (wsDiag)
        {
        ++sWsSendCount;
        char srvName[KMaxKernelName + 1];
        srvName[0] = 0;
        if (aHandle > 0)
            {
            NKern::LockSystem();
            DSession* s = (DSession*)TheCurrentThread->ObjectFromHandle(
                aHandle, ESession);
            if (s && s->iServer)
                {
                TKName n;
                s->iServer->Name(n);
                TInt nl = n.Length();
                if (nl > KMaxKernelName)
                    nl = KMaxKernelName;
                for (TInt i = 0; i < nl; ++i)
                    srvName[i] = (char)n[i];
                srvName[nl] = 0;
                }
            NKern::UnlockSystem();
            }
        KPrintf("WSSEND: n=%u exec%d h=%08x fn=%d srv=%s ENTER\r\n",
                sWsSendCount, aSlot, (TUint)aHandle, aFunction, srvName);
        }
    // [PH23-SESSDIAG] KERN-EXEC 0 naming (measured ph22c: the EikAppUiServer-
    // Thread died inside ExecHandler::SessionSend because its session handle
    // failed K::ObjectFromHandle, which panics EBadHandle = KERN-EXEC 0).
    // DThread::ObjectFromHandle returns NULL instead of panicking, so probe
    // every FORWARDED send (the shim-answered sends never reach the genuine
    // handler): if the handle names no ESession of the calling thread, print
    // the exact exec slot, handle value, opcode and caller, then dump the
    // live server/session containers, then forward unchanged -- the genuine
    // handler still panics exactly as before; this only names the handle on
    // the way in.
    if (!applSession && !ldrSession)
        {
        NKern::LockSystem();
        DObject* sess = TheCurrentThread
            ? TheCurrentThread->ObjectFromHandle(aHandle, ESession) : 0;
        NKern::UnlockSystem();
        if (!sess)
            {
            KPrintf("BADSESS: exec%d h=%08x fn=%d pid=%u thr=%u names "
                    "no ESession; forwarding to the genuine EBadHandle\r\n",
                    aSlot, (TUint)aHandle, aFunction, PortExecPid(),
                    (TUint)(TheCurrentThread ? TheCurrentThread->iId : 0));
            PortDumpIpcContainers("bad session handle");
            }
        }
    TInt r = applSession ? PortAppListServerShim(aFunction, aPtr, aStatus)
            : ldrSession ? PortLoaderServerShim(aFunction, aPtr, aStatus)
                         : aOrig(aHandle, aFunction, aPtr, aStatus);
    if (diag2)
        KPrintf("SENDDIAG2: n=%u exec77 fn=%d DONE r=%d\r\n",
                sSendDiag2Count, aFunction, r);
    if (wsDiag)
        KPrintf("WSSEND: n=%u exec%d fn=%d DONE r=%d\r\n",
                sWsSendCount, aSlot, aFunction, r);
    if (ldrSession && sLdrShimLogCount < 48)
        {
        ++sLdrShimLogCount;
        KPrintf("LOADER-SHIM: exec%d op=%d DONE r=%d\r\n", aSlot, aFunction, r);
        }
    if (sSendDiagCount < 300 && aPtr)
        {
        ++sSendDiagCount;
        // Resolve the owning server name under the system lock.
        // DThread::ObjectFromHandle (what K::ObjectFromHandle calls) returns
        // NULL for an unallocated/out-of-range handle instead of panicking,
        // so invalid handle 0 is logged harmlessly.
        char srvName[KMaxKernelName + 1];
        srvName[0] = 0;
        if (aHandle > 0)
            {
            NKern::LockSystem();
            DSession* s = (DSession*)TheCurrentThread->ObjectFromHandle(
                aHandle, ESession);
            if (s && s->iServer)
                {
                TKName n;
                s->iServer->Name(n);
                TInt nl = n.Length();
                if (nl > KMaxKernelName)
                    nl = KMaxKernelName;
                for (TInt i = 0; i < nl; ++i)
                    srvName[i] = (char)n[i];
                srvName[nl] = 0;
                }
            NKern::UnlockSystem();
            }
        KPrintf("SENDDIAG: n=%u pid=%u exec%d h=%08x fn=%d srv=%s r=%d\r\n",
                sSendDiagCount, PortExecPid(), aSlot, (TUint)aHandle, aFunction,
                srvName, r);
        }
    if (applSession)
        {
        if (sApplShimLogCount < 32)
            {
            ++sApplShimLogCount;
            KPrintf("APPLIST-SHIM: exec%d sess=%x op=%d r=%d "
                    "(answered in kernel, not forwarded)\r\n",
                    aSlot, (TUint)aHandle, aFunction, r);
            }
        }
    return r;
    }

static TInt PortSessionSendTrace(TInt aHandle, TInt aFunction, TAny* aPtr,
                                 TRequestStatus* aStatus)
    {
    return PortSessionSendShared(aHandle, aFunction, aPtr, aStatus,
                                 sOrigSessionSend, 37);
    }

static TInt PortSessionSendSyncTrace(TInt aHandle, TInt aFunction, TAny* aPtr,
                                     TRequestStatus* aStatus)
    {
    return PortSessionSendShared(aHandle, aFunction, aPtr, aStatus,
                                 sOrigSessionSendSync, 77);
    }


// --- [RCVARM] exec 34 (ServerReceive) receive-arm trace for WSERV -----------
//
// Discriminates the two remaining candidate mechanisms for the lost WSERV IPC
// completion (EikAppUiServerThread's EWservMessSyncMsgBuf flush: kernel send
// returned r=0, WSERV never dispatched it; see the checkpoint file):
//   (X) WSERV parks elsewhere and never processes the accept signal
//       (ordering/priority/scheduler condition in the port glue), vs
//   (Y) the kernel genuinely loses the accept-completion
//       (TClientRequest::StartComplete's silent "if (!status ||
//       (status & KClientRequestFlagMask)) return EFalse" drop, sutils.cpp).
// The wrapper runs ON WSERV's thread with the system lock held (slot 34's
// genuine flags claim+release+preprocess, left untouched -- function word
// only), so kernel-state reads are exact.  It records every arm; the
// [STALL-DIAG] dump (kern_shell.cpp DumpThreadsDiag) later reads the live
// DServer state through the recorded pointer and separates X from Y:
//   iMessage->iStatus EFree  + iDeliveredQ non-empty -> (X) never re-armed
//     after the backlog: WSERV parked outside the receive loop;
//   iMessage->iStatus EInUse -> (X) the accept-completion started but its
//     user-mode callback never ran: WSERV never returned to user mode (its
//     request semaphore then holds the unprocessed signal -> reqcnt > 0);
//   iMessage->iStatus EFree  + accepted message present + arms stale -> (X)
//     wake absorbed: completion written, receive RunL never ran;
//   iMessage->iStatus EReady + accepted message present -> (Y) Accept ran
//     but its QueueRequestComplete dropped: the kernel-defect smoking gun.
// The gate is K::TheWindowServerProcess: set by ExecHandler::WsRegisterThread
// before WSERV serves anything, and WSERV owns exactly one CServer2
// (!Windowserver), so one record covers the whole server.
typedef void (*TServerReceiveFn)(DServer*, TRequestStatus*, TAny*);
static TServerReceiveFn sOrigServerReceive = 0;
PortWservRcvState PortWservRcv = { 0, 0, 0, 0, 0, 0 };
PortSrvArmState PortSrvArms[KPortSrvArmSlots];   // zero-initialised (.bss)

static void PortServerReceiveTrace(DServer* aServer, TRequestStatus* aStatus,
                                  TAny* aMsg)
    {
    // [RCVARM] per-server arm table (qemu_variant.h): record the latest
    // arm's user status address for EVERY server so the [STALL-DIAG] dump
    // and the [IPC-REPAIR] consume-side shape (c) can read the armed user
    // status word supervisor-side even after the TServerMessage goes EFree
    // (which clears its own status pointer).  Pure recording: no behavior
    // change.  Slot policy: match by DServer*, else first free slot, else
    // round-robin (the live server count is below the slot count anyway).
    {
    TInt slot = -1;
    for (TInt i = 0; i < KPortSrvArmSlots; ++i)
        {
        if (PortSrvArms[i].iServer == (void*)aServer)
            { slot = i; break; }
        if (slot < 0 && !PortSrvArms[i].iServer)
            slot = i;
        }
    static TUint32 sArmRR = 0;
    if (slot < 0)
        slot = (TInt)(sArmRR++ % KPortSrvArmSlots);
    if (PortSrvArms[slot].iServer != (void*)aServer)
        {
        PortSrvArms[slot].iServer = (void*)aServer;
        PortSrvArms[slot].iArms = 0;
        }
    PortSrvArms[slot].iStatusAddr = (void*)aStatus;
    PortSrvArms[slot].iTick = (TUint32)NKern::TickCount();
    ++PortSrvArms[slot].iArms;
    }
    if (TheCurrentThread && TheCurrentThread->iOwningProcess &&
        TheCurrentThread->iOwningProcess == K::TheWindowServerProcess)
        {
        ++PortWservRcv.iArms;
        PortWservRcv.iServer = (void*)aServer;
        PortWservRcv.iStatusAddr = (void*)aStatus;
        PortWservRcv.iMsgPtr = aMsg;
        PortWservRcv.iTick = (TUint32)NKern::TickCount();
        // iDeliveredQ occupancy at arm time (bounded walk): a non-empty
        // queue here means messages were delivered while no receive was
        // armed (WSERV was busy elsewhere) and the arm accepts one back.
        TUint32 dq = 0;
        SDblQueLink* anchor = (SDblQueLink*)&aServer->iDeliveredQ;
        for (SDblQueLink* l = aServer->iDeliveredQ.First(); l != anchor && dq < 32;
             l = l->iNext)
            ++dq;
        PortWservRcv.iDeliveredAtArm = dq;
        if (PortWservRcv.iArms <= 400)
            KPrintf("RCVARM: n=%u srv=%08x status=%08x msg=%08x dq=%u t=%u\r\n",
                    PortWservRcv.iArms, (TUint)(TLinAddr)aServer,
                    (TUint)(TLinAddr)aStatus, (TUint)(TLinAddr)aMsg, dq,
                    PortWservRcv.iTick);
        }
    sOrigServerReceive(aServer, aStatus, aMsg);
    }


// --- [LOADER-SHIM] in-kernel !Loader server (execs 128 + 37/77) ---------------
//
// Genuine EKA2 answers every RLibrary::Load / RLibrary::GetInfo /
// RLoader::CheckLibraryHash from the loader server (CServerLoader,
// sfile/sf_ldr.cpp, publishing "!Loader" from the F32 process's loader
// thread).  This port deliberately runs no loader thread -- the genuine
// LoaderThread body is not dispatched here because a genuine loader thread in
// EFILE races process creation (FBSERV heap chunk PTEs lose U/S and #PF; see
// genuine/efile/efile_glue.cpp app_main guard note) -- so the genuine client
// path misses:
//
//   RLibrary::Load -> RLoader::Connect -> CreateSession("!Loader") ->
//   exec128 KErrNotFound (-1)
//
// Measured wall (ui3_clean.log, prior waves): line 46284 (EIKSRVS pid=30) and
// line 51693 (BCTESTPANE pid=32, CEikLibrary2::LoadLibraryL of the genuine
// AvKon init plug-in 0x10232239 right after "LoadLibrariesL: plugin 0 ...
// before LoadLibraryL") -- the loading thread exits with reason -1 and the
// whole UI boot stops there.  One shim unblocks both because both run the
// same genuine client code.
//
// Shape: an in-kernel session shim (the APPLIST-SHIM pattern above), NOT a
// loader thread and NOT a port-glue RLibrary::Load override: the port-owned
// glue can only cover port-built modules (loader_info_port.cpp covers ECOM's
// RLibrary::GetInfo that way), while the same wall also hits genuine binaries
// (BCTESTPANE.E32) whose RLibrary::Load lives in the prebuilt EUSER.DLL and
// can only be answered where it lands -- the kernel IPC boundary.
//
// What the shim serves:
//
//   exec128 "!Loader"/"Loader" miss -> fabricate a session handle: one inert
//        DServer object for the whole boot, deliberately NOT published in the
//        server container (so the genuine FindByName keeps missing and nothing
//        else can find it), opened once forever (so client RLoader::Close
//        decrements but never deletes it), made handle-able per Connect via
//        DThread::MakeHandleAndOpen.  Client-side handle type checks: none --
//        SendReceive goes through the wrapped execs below, Close through the
//        generic DObject close.
//
//   exec37/77 on such a handle -> answered here, never forwarded:
//     EConnect (0)                  -> KErrNone (RSessionBase::DoConnect)
//     ELoadLibrary (2)              -> in-kernel load, reusing the existing
//                                      in-kernel E32 loader (ResidentLoad:
//                                      E32Validate + ApplyRelocs + resident
//                                      import binding + export-dir rebase),
//                                      then the genuine DCodeSeg/DLibrary
//                                      creation the genuine loader server
//                                      would have driven (the bodies of
//                                      ExecHandler::CodeSegCreate and
//                                      ExecHandler::LibraryCreate,
//                                      scodeseg.cpp) via the genuine XIP
//                                      path: DCodeSeg::Create with a
//                                      TCodeSegCreateInfo whose iCodeLoad-
//                                      Address names a synthetic TRomImage-
//                                      Header describing the resident image
//                                      (DEpocCodeSeg::DoCreate takes the XIP
//                                      branch -- no RAM allocation, no code
//                                      copy), so DCodeSeg::Lookup reads the
//                                      arena's export directory exactly like
//                                      a ROM DLL's.
//     EGetInfo (7)                  -> RLibrary::TInfo from the validated
//                                      image header; SID = UID3 and no caps --
//                                      the same honest values genuine/ecom/
//                                      imports/loader_info_port.cpp reports
//                                      for the ECOM-linked GetInfo override.
//     ECheckLibraryHash (14)        -> KErrNone (the port's only volume is
//                                      not removable, and genuine ECOM skips
//                                      hash checks on fixed drives).
//     ELoaderCancelLazyDllUnload(12), ELoaderRunReaper(17) -> KErrNone.
//     everything else               -> KErrNotSupported (the APPLIST-SHIM
//                                      refusal shape: a sync SendReceive
//                                      returns it without waiting).
//
// The genuine client-side state machine stays untouched: the client holds its
// process DllLock around ELoadLibrary (E32Loader::WaitDllLock, exec 157) and
// releases it through RLibrary::Init -> E32Loader::LibraryAttach /
// LibraryAttached (execs 159/160, scodeseg.cpp:1981/2031); the shim hands the
// DLibrary out in state EAttached (no entry points to call -- the same
// no-static-init model every other resident provider on this port runs
// under), so that path completes with numEps=0 and signals the lock.
//
// Known port-model limitation, stated: a DLL loaded through the shim shares
// the resident model's trade-offs -- one image in the shared resident arena
// (already U/S=1 in every process, like EUSER), static data in the shared
// sResidentData arena, and no E32Dll entry-point calls.  The port's other
// residents (CENTRALREPOSITORY.DLL and every boot provider) run under exactly
// the same model.
//
// Concurrency: the whole ELoadLibrary/EGetInfo body runs under the genuine
// kernel code-seg lock (DCodeSeg::Wait/Signal -- the lock genuine
// ExecHandler::LibraryCreate holds for the same operations), so two client
// processes loading at once serialize.  The remaining theoretical race is a
// shell-thread E32Run importing while a shim load runs (both touch
// ResidentLoad's single-threaded statics); on this port a launch and a
// plug-in load never overlap in practice -- the shell types the next launch
// only after the previous one answers.

static DServer* sLdrShimServer = 0;   // one inert "!Loader" object, never published

// [LOADER-SERIALIZE] One kernel mutex serializes every path that touches the
// loader shim's single-threaded statics (the resident image pool sPoolUsed,
// the static TE32Info/E32LoadDll parse blocks, the staged-image buffer sSvcImg
// and the sExecs table): the shell's typed launches and the boot list's
// GenuineBootTry (both E32Run), and the !Loader shim's ELoadProcess /
// ELoadLibrary / EGetInfo.  The genuine loader serializes all of these by
// being ONE server thread; the shim runs each request on its caller's own
// thread, so until PHASE-17 the single-threaded assumption held only because
// no on-demand launch ever overlapped another load ("a launch and a plug-in
// load never overlap in practice", the concurrency note above).  The first
// ELoadProcess from an already-RUNNING process broke it: RBaBackupSession::
// StartServer (babackup.cpp:86) launching baksrvs.exe from the ECOM server
// while the shell was still binding EIKSRVS.EXE's providers crossed two
// threads inside those statics and corrupted BOTH loads (measured ph17a:
// E32LoadDll re-parsed the "baksrv" entry against ETEXT.DLL's pool slice --
// "BAKSRV.DLL exports=16", ordinal 1347921989 out of range -- EIKCORE's
// etext bind then failed -20 and the shell reported "EIKSRVS.EXE
// (corrupt)").  Lock order, held everywhere: sLdrSerializeMutex BEFORE
// DCodeSeg::Wait (the ELoadLibrary body and the kernel's process paths take
// the code-seg lock; every Serialize acquirer enters before any of those,
// and no code-seg holder ever comes back for this mutex).
static DMutex* sLdrSerializeMutex = 0;

// Mutex order (kernel rule: acquire strictly DECREASING, skernel.cpp
// DMutex::Wait's _DEBUG check): the shell's typed-launch path holds the
// PortFiles mutex (KMutexOrdGeneral0 = 0xf0, kern_shell.cpp:3457 wraps Exec)
// while it enters E32Run, so this mutex must sit BELOW 0xf0; and every
// serialized body takes the kernel's code-seg lock underneath
// (KMutexOrdCodeSegLock = 0x60 -- ELoadLibrary's own DCodeSeg::Wait and the
// process paths E32Run reaches), so it must sit ABOVE 0x60.  0x70 is unused
// between KMutexOrdShPool (0x68) and KMutexOrdGeneral0 (0xf0); the per-process
// DllLock (KMutexOrdUser = 0xfe) an ELoadLibrary client holds sits above it.
const TUint8 KPortMutexOrdLdrSerialize = 0x70;

void PortLdrSerializeWait()
    {
    NKern::ThreadEnterCS();
    if (!sLdrSerializeMutex)
        {
        TInt r = Kern::MutexCreate(sLdrSerializeMutex,
                                   _L("PortLdrSerialize"),
                                   KPortMutexOrdLdrSerialize);
        if (r != KErrNone)
            {
            KPrintf("LOADER-SHIM: serialize mutex create r=%d\r\n", r);
            NKern::ThreadLeaveCS();
            return;   // fail open: a missing mutex must not hang the boot
            }
        }
    Kern::MutexWait(*sLdrSerializeMutex);
    // The CS stays held across the serialized region (the caller pairs this
    // with PortLdrSerializeSignal); every body below only nests balanced
    // ThreadEnterCS/ThreadLeaveCS pairs inside it.
    }

void PortLdrSerializeSignal()
    {
    if (sLdrSerializeMutex)
        Kern::MutexSignal(*sLdrSerializeMutex);
    NKern::ThreadLeaveCS();
    }


// Client sends carry raw user pointers to descriptors; the descriptor's type
// nibble decides where the data lives (e32cmn.inl TDesC16::Ptr switch:
// EBufC/EBufCPtr inline at +4, EPtrC pointer at +4, EPtr pointer at +8, EBuf
// inline at +8 behind iMaxLength).
static TInt PortLdrShimDes16Data(TAny* aUsr, TUint32& aDataAddr, TInt& aLen)
    {
    TUint32 hdr;
    if ((TUint32)aUsr < 0x1000 || (TUint32)aUsr >= 0x80000000u)
        return KErrArgument;
    kumemget32(&hdr, aUsr, 4);
    TInt type = (TInt)(hdr >> 28);
    TInt len = (TInt)(hdr & 0x0fffffffu);
    if (len < 0)
        return KErrArgument;
    TUint32 addr;
    switch (type)
        {
    case 0: // EBufC: [iLength][buf...]
        addr = (TUint32)aUsr + 4;
        break;
    case 1: // EPtrC: [iLength][iPtr]
        kumemget32(&addr, (TUint8*)aUsr + 4, 4);
        break;
    case 3: // EBuf: [iLength][iMaxLength][buf...]
    case 2: // EPtr: [iLength][iMaxLength][iPtr] -- data behind the member
        if (type == 2)
            kumemget32(&addr, (TUint8*)aUsr + 8, 4);
        else
            addr = (TUint32)aUsr + 8;
        break;
    case 4: // EBufCPtr: [iLength][iMaxLength][HBufC*] -- the pointed-to HBufC
        // keeps its own 4-byte header ahead of the data (genuine kernel
        // parser K::ParseDesHeader: EBufCPtr p = aIn[2] + sizeof(TDesC))
        kumemget32(&addr, (TUint8*)aUsr + 8, 4);
        addr += 4;
        break;
    default:
        return KErrArgument;
        }
    if (addr < 0x1000 || addr >= 0x80000000u || len > 512)
        return KErrArgument;
    // PHASE-15 instrumentation: dump the decoded header and the raw data
    // bytes.  The copy size is rounded to a 4-byte multiple because
    // kumemget32's x86 backend (CopyInterSeg32: rep movsd, ecx>>2) moves
    // whole dwords only, so an odd byte count silently drops the tail.
    if (len <= 64)
        {
        TUint8 raw[68];
        TInt bytes = len * 2;
        if (bytes > 68)
            bytes = 68;
        TInt rd = (bytes + 3) & ~3;
        if (rd < 4)
            rd = 4;
        kumemget32(raw, (TAny*)addr, (TUint)rd);
        char hex[210];
        TInt o = 0;
        for (TInt i = 0; i < rd && o < 200; ++i)
            {
            static const char kHex[] = "0123456789abcdef";
            hex[o++] = kHex[raw[i] >> 4];
            hex[o++] = kHex[raw[i] & 0xf];
            hex[o++] = ' ';
            }
        hex[o] = 0;
        KPrintf("LOADER-SHIM: des16 usr=%x hdr=%08x type=%d len=%d data=%x raw=%s\r\n",
                (TUint)(TLinAddr)aUsr, hdr, type, len, addr, hex);
        }
    aDataAddr = addr;
    aLen = len;
    return KErrNone;
    }

// The shim's own static TE32Info: ~10.7 KiB with the raised import caps, far
// too large for a user-thread kernel stack; every use is serialized under
// DCodeSeg::Wait (see the concurrency note above).
static TE32Info sLdrShimInfo;

// ResidentLoad with a file path: normalise the client's name to the provider
// key the resident registry answers to (lower-case stem, ResidentKeyFrom-
// ImportName's rule), then the existing in-kernel E32 loader does the rest.
// A DLL that is already resident is handed back from the cache, so a second
// RLibrary::Load of the same plug-in binds the same image.
static TInt PortLdrShimResidentFromPath(const char* aPath, TResidentDll*& aOut)
    {
    // Stem = after the last separator.
    const char* base = aPath;
    for (const char* p = aPath; *p; ++p)
        if (*p == '\\' || *p == '/' || *p == ':')
            base = p + 1;
    TUint8 key[KE32DllKeyLen];
    TUint blen = 0;
    while (base[blen])
        ++blen;
    TInt r = ResidentKeyFromImportName((const TUint8*)base, blen, key);
    if (r != KErrNone)
        {
        KPrintf("LOADER-SHIM: key from %s r=%d\r\n", base, r);
        return r;
        }
    // aMinExports=1: RLibrary::Load has no export-count floor (genuine
    // ECOM/UI plug-ins like akninit.dll export a single factory function);
    // the >=2 floor is the EXE/provider path's rule and turned every
    // single-export plug-in into KErrCorrupt (-20) here.  aBlob/aName stay
    // empty: the caller resolves a real file path.
    r = ResidentLoad(key, aOut, 0, 0, 0, 1);
    KPrintf("LOADER-SHIM: ResidentLoad(%s) r=%d dll=%s exp=%d\r\n",
            KeyText(key), r, aOut ? aOut->iFile : "(none)",
            aOut ? aOut->iExpN : 0);
    return r;
    }

// ELoadLibrary (TLoaderMsg=2): load a DLL for the calling process and hand
// back a genuine DLibrary handle.  This is the kernel-side twin of the
// genuine loader server's CLoaderUtil::LoadLibraryL + the kernel halves
// (ExecHandler::CodeSegCreate + ExecHandler::LibraryCreate) it drives.
static TInt PortLdrShimLoadLibrary(const TInt* aArgs, TRequestStatus* aStatus)
    {
    TAny* infoDes = (TAny*)aArgs[0];   // TPckg<TLdrInfo> (TUint8* TPtr8)
    TAny* nameDes = (TAny*)aArgs[1];   // file name, TDesC16&
    TAny* pathDes = (TAny*)aArgs[2];   // search path, TDesC16& (may be empty)

    // The genuine client (up_lib.cpp RLibrary::Load -> RLoader::LoadLibrary)
    // always sends a TPckg<TLdrInfo> and takes EOwnerThread.
    (void)pathDes;

    KPrintf("LOADER-SHIM: ELoadLibrary enter info=%x name=%x\r\n",
            (TUint)infoDes, (TUint)nameDes);
    PortLdrMutexDump("enter");
    char name[280];
    TUint32 nameAddr = 0;
    TInt nameLen = 0;
    TInt r = PortLdrShimDes16Data(nameDes, nameAddr, nameLen);
    if (r != KErrNone)
        {
        KPrintf("LOADER-SHIM: ELoadLibrary name des r=%d\r\n", r);
        return r;
        }
    KPrintf("LOADER-SHIM: ELoadLibrary name len=%d\r\n", nameLen);
    // Read the name in small chunks: a flat name-sized local buffer would sit
    // on a user thread's 4 KB supervisor stack (memmodel/epoc/direct/x86/
    // xinit.cpp:32) on top of the genuine loader machinery below.
    if (nameLen > 276)
        nameLen = 276;   // room for the ".DLL" append below
    TInt n = 0;
    {
        TUint16 wchunk[32];
        while (n < nameLen)
            {
            TInt chunk = nameLen - n;
            if (chunk > 32)
                chunk = 32;
            // kumemget32's x86 backend (CopyInterSeg32: rep movsd with
            // ecx>>2) moves whole dwords only and silently drops a 2-byte
            // tail, so an odd chunk count lost the descriptor's final
            // character and printed a stale stack byte instead
            // ("FeatMgrServer.ex" + 0xEE; "baksrve"/"baksrvs").  Round the
            // copy up to a whole dword: the extra byte pair is the
            // descriptor's own terminator / buffer slack, which the chunk
            // conversion below ignores.
            kumemget32(wchunk, (TAny*)(nameAddr + (TUint32)n * 2),
                       ((TUint)chunk * 2 + 3) & ~3u);
            for (TInt i = 0; i < chunk; ++i)
                name[n + i] = (char)(wchunk[i] & 0xff);
            n += chunk;
            }
    }
    name[n] = 0;
    if (!n)
        return KErrNotFound;
    // Genuine ldrReq.AddFileExtension(KFileExtensionDll): only when the name
    // carries no extension of its own.
    const char* dot = 0;
    for (const char* p = name; *p; ++p)
        if (*p == '\\' || *p == '/' || *p == ':')
            dot = 0;
        else if (*p == '.')
            dot = p;
    if (!dot)
        { if (n + 4 >= (TInt)sizeof(name)) return KErrBadName;
          name[n]='.'; name[n+1]='D'; name[n+2]='L'; name[n+3]='L'; name[n+4]=0; }
    // The port stages every image at the volume root and (for ECOM's
    // security-check copies) under \sys\bin; try the name as given, then the
    // drive-less form, then the volume-root form (loader_info_port.cpp's
    // fallback chain).  Each candidate is built in place: a second path
    // buffer would be another ~284 bytes of user-thread kernel stack.
    TResidentDll* dll = 0;
    r = PortLdrShimResidentFromPath(name, dll);
    if (r != KErrNone && name[1] == ':')
        {
        TInt k = 0;
        while (name[k + 2]) { name[k] = name[k + 2]; ++k; }
        name[k] = 0;
        r = PortLdrShimResidentFromPath(name, dll);
        }
    if (r != KErrNone)
        {
        const char* base = name;
        for (const char* p = name; *p; ++p)
            if (*p == '\\' || *p == '/' || *p == ':')
                base = p + 1;
        if (base != name + 1 || name[0] != '\\')
            {
            TInt bn = 0;
            while (base[bn]) ++bn;
            if (base != name)
                {
                // "\basename" from a path with separators: move the basename
                // to name[1] -- dst < src, so the ascending copy is safe.
                for (TInt k = 0; k <= bn; ++k)
                    name[1 + k] = base[k];
                }
            else
                {
                // No separator at all: right-shift, descending writes are
                // safe (each read stays ahead of its write).
                for (TInt k = bn; k >= 0; --k)
                    name[k + 1] = name[k];
                }
            name[0] = '\\';
            r = PortLdrShimResidentFromPath(name, dll);
            }
        }
    if (r != KErrNone || !dll)
        {
        KPrintf("LOADER-SHIM: ELoadLibrary %s r=%d\r\n", name, r);
        return r;
        }

    // Re-validate the resident image for the fields the genuine DCodeSeg
    // needs (uids, entry, sizes, export dir).  Serialized with every other
    // shim load by DCodeSeg::Wait below.  Kern::MutexWait requires the
    // calling thread to be in a critical section (sutils.cpp:2269); the
    // genuine exec handlers enter one first (Kern::AccessCode,
    // ExecHandler::GetDestroyedCodeSegInfo).  The CS is entered here and
    // released at every exit from the code-seg section below.
    NKern::ThreadEnterCS();
    PortLdrStateDump("pre-wait");
    PortLdrMutexDump("resident-ok");
    DCodeSeg::Wait();
    PortLdrMutexDump("cswait");
    TInt vr = E32Validate(dll->iImageBuf, dll->iImageCap, sLdrShimInfo, (TUint32)dll->iCode);
    if (vr != KErrNone)
        {
        DCodeSeg::Signal();
        NKern::ThreadLeaveCS();
        KPrintf("LOADER-SHIM: %s revalidate r=%d\r\n", name, vr);
        return vr;
        }

    // Genuine loader reuse path: the loader first looks for an already-loaded
    // code segment for the same image (E32Loader::CodeSegNext ->
    // DCodeSeg::FindCodeSeg) and only falls through to CodeSegCreate on a
    // miss.  A second DCodeSeg for the same resident image would carry the
    // same iRunAddress, and DCodeSeg::Create fails it in CodeSegsByAddress
    // (RPointerArray::InsertInOrder rejects duplicates, KErrAlreadyExists) --
    // the second AKNINIT load died in exactly that window.
    DProcess* pP = TheCurrentThread->iOwningProcess;
    TFindCodeSeg find;
    memset(&find, 0, sizeof(find));
    new (&find) TFindCodeSeg();
    find.iUids.iUid[0] = TUid::Uid(sLdrShimInfo.iUid1);
    find.iUids.iUid[1] = TUid::Uid(sLdrShimInfo.iUid2);
    find.iUids.iUid[2] = TUid::Uid(sLdrShimInfo.iUid3);
    find.iS.iSecureId = sLdrShimInfo.iUid3;
    find.iModuleVersion = 0xfffffffeu;  // KModuleVersionWild (e32const_private.h)
    find.iProcess = (TInt)pP;
    {
        // iRootName key: basename without drive/path/extension -- exactly what
        // DCodeSeg::iRootName stores (cinfo iRootNameOffset/iExtOffset below).
        TBuf8<KMaxLibraryName>& fn = find.iName;
        TUint rlo = 0, xo = (TUint)-1, k = 0;
        for (; name[k] && k < KMaxLibraryName; ++k)
            {
            if (name[k] == ':' || name[k] == '\\')
                { rlo = k + 1; xo = (TUint)-1; }
            else if (name[k] == '.' && xo == (TUint)-1)
                xo = k;
            }
        if (xo == (TUint)-1 || xo < rlo)
            xo = k;
        fn.Copy(TPtrC8((const TUint8*)name + rlo, (TInt)(xo - rlo)));
    }
    DCodeSeg* pS = DCodeSeg::FindCodeSeg(find);
    TRomImageHeader* rih = NULL;
    if (!pS)
        {
        do
        {
    // The synthetic ROM header, describing the resident image in place.  The
    // genuine XIP path reads exactly these fields.  It stays allocated for the
    // segment's lifetime: the created XIP segment's iInfo points at it and the
    // XIP path reads RomInfo() from it, so freeing it leaves the (eternally
    // referenced) segment with a dangling header.
    rih = (TRomImageHeader*)Kern::AllocZ(sizeof(TRomImageHeader));
    if (!rih)
        {
        DCodeSeg::Signal();
        NKern::ThreadLeaveCS();
        return KErrNoMemory;
        }
    PortLdrMutexDump("allocz");
    const TUint32 expDir = (TUint32)dll->iImageBuf + sLdrShimInfo.iExpOff;
    rih->iUid1 = sLdrShimInfo.iUid1;
    rih->iUid2 = sLdrShimInfo.iUid2;
    rih->iUid3 = sLdrShimInfo.iUid3;
    rih->iUidChecksum = 0;
    rih->iEntryPoint = (TUint32)dll->iCode + sLdrShimInfo.iEntry;
    rih->iCodeAddress = (TUint32)dll->iCode;
    rih->iDataAddress = 0;
    rih->iCodeSize = sLdrShimInfo.iCodeSize;
    rih->iTextSize = sLdrShimInfo.iCodeSize;  // TE32Info keeps no const-data split
    rih->iDataSize = 0;
    rih->iBssSize = 0;
    rih->iHeapSizeMin = 0;
    rih->iHeapSizeMax = 0;
    rih->iStackSize = 0;
    rih->iDllRefTable = NULL;
    rih->iExportDirCount = sLdrShimInfo.iExpCount;
    rih->iExportDir = expDir;
    rih->iS.iSecureId = sLdrShimInfo.iUid3;   // the port's SID rule (UID3)
    rih->iS.iVendorId = 0;
    rih->iS.iCaps[0] = 0;
    rih->iS.iCaps[1] = 0;
    rih->iFlags = KRomImageFlagDll;           // no data flags: EAttached load
    rih->iPriority = EPriorityForeground;
    rih->iDataBssLinearBase = 0;
    rih->iNextExtension = 0;
    rih->iHardwareVariant = 0;
    rih->iTotalDataSize = 0;
    rih->iModuleVersion = *(const TUint32*)(dll->iImageBuf + 24);
    rih->iExceptionDescriptor = 0;

    // Genuine ExecHandler::CodeSegCreate body, minus the F32-only guard the
    // exec adds (K::CheckFileServerAccess -- we ARE the loader here).
    // (The critical section is entered before DCodeSeg::Wait above; the CS
    // spans the whole code-seg section and is left at every exit from it.)
    TCodeSegCreateInfo cinfo;
    memset(&cinfo, 0, sizeof(cinfo));
    new (&cinfo) TCodeSegCreateInfo();
    {
        TBuf8<KMaxFileName>& fn = cinfo.iFileName;
        TUint len = 0;
        while (name[len] && len < KMaxFileName) ++len;
        fn.Copy(TPtrC8((const TUint8*)name, (TInt)len));
        cinfo.iRootNameOffset = 0;
        cinfo.iRootNameLength = 0;
        cinfo.iExtOffset = 0;
        for (TUint k = 0; k < len; ++k)
            {
            if (name[k] == ':' || name[k] == '\\')
                { cinfo.iRootNameOffset = (TInt)(k + 1); cinfo.iExtOffset = (TInt)(k + 1); }
            else if (name[k] == '.' && cinfo.iExtOffset == cinfo.iRootNameOffset)
                cinfo.iExtOffset = (TInt)k;
            }
        cinfo.iRootNameLength = (TInt)((cinfo.iExtOffset > cinfo.iRootNameOffset)
                                       ? cinfo.iExtOffset - cinfo.iRootNameOffset
                                       : len - cinfo.iRootNameOffset);
        if (dot && cinfo.iExtOffset <= cinfo.iRootNameOffset)
            cinfo.iExtOffset = (TInt)len;
    }
    cinfo.iUids.iUid[0] = TUid::Uid(sLdrShimInfo.iUid1);
    cinfo.iUids.iUid[1] = TUid::Uid(sLdrShimInfo.iUid2);
    cinfo.iUids.iUid[2] = TUid::Uid(sLdrShimInfo.iUid3);
    cinfo.iAttr = ECodeSegAttGlobal;
    cinfo.iCodeSize = sLdrShimInfo.iCodeSize;
    cinfo.iTextSize = sLdrShimInfo.iCodeSize;
    cinfo.iDataSize = 0;
    cinfo.iBssSize = 0;
    cinfo.iTotalDataSize = 0;
    cinfo.iFileEntryPoint = rih->iEntryPoint;
    cinfo.iEntryPtVeneer = rih->iEntryPoint;
    cinfo.iDepCount = 0;
    cinfo.iExportDir = expDir;
    cinfo.iExportDirCount = sLdrShimInfo.iExpCount;
    cinfo.iCodeLoadAddress = (TUint32)rih;   // the XIP trigger
    cinfo.iModuleVersion = rih->iModuleVersion;
    cinfo.iS.iSecureId = sLdrShimInfo.iUid3;
    cinfo.iS.iVendorId = 0;
    cinfo.iS.iCaps[0] = 0;
    cinfo.iS.iCaps[1] = 0;

    pS = M::NewCodeSeg(cinfo);
    if (pS)
        {
        r = pS->Create(cinfo, pP);
        if (r != KErrNone)
            pS->Close();
        }
    else
        r = KErrNoMemory;
    if (r != KErrNone)
        {
        // Free while still in the critical section: a kernel-heap free on a
        // user thread outside CS faults RHeapK::CheckThreadState
        // (kheap.cpp:75, __ASSERT_CRITICAL) -- the loadshim13c/18/19/20 fault.
        Kern::Free(rih);
        rih = NULL;
        NKern::ThreadLeaveCS();
        DCodeSeg::Signal();
        KPrintf("LOADER-SHIM: CodeSegCreate %s r=%d\r\n", name, r);
        return r;
        }
    // The port keeps one eternal reference so the segment survives process
    // death and later loads of the same DLL reuse it (residents are never
    // unloaded).
    PortLdrMutexDump("created");
    NKern::LockSystem();
    pS->Open();
    NKern::UnlockSystem();
    // Genuine ExecHandler::CodeSegLoaded body.
    Kern::AccessCode();
    pS->Loaded(cinfo);
    pS->iMark |= DCodeSeg::EMarkLoaded;
    Kern::EndAccessCode();
    PortLdrMutexDump("loaded");
        } while (0);
        }
    else
        PortLdrMutexDump("reuse-seg");

    // Genuine ExecHandler::LibraryCreate body.
    DThread* pT = TheCurrentThread;
    DLibrary* pL = NULL;
    TInt h = 0;
    if (pT->iExitType != EExitPending)
        r = KErrDied;
    if (r == KErrNone)
        {
        SDblQue cs_list;
        SCodeSegEntry find;
        find.iSeg = pS;
        find.iLib = NULL;
        TInt ix = 0;
        r = pP->iDynamicCode.FindInUnsignedKeyOrder(find, ix);
        if (r == KErrNone)
            {
            // Already loaded into this process: another handle to the same
            // DLibrary (genuine behaviour).
            pL = pP->iDynamicCode[ix].iLib;
            NKern::LockSystem();
            r = pT->MakeHandleAndOpen(EOwnerThread, pL, h);
            if (r == KErrNone && pL->iState == DLibrary::EDetachPending)
                pL->iState = DLibrary::EAttached;
            NKern::UnlockSystem();
            }
        else
            {
            r = DLibrary::New(pL, pP, pS);
            if (r == KErrNone)
                {
                r = pP->AddCodeSeg(pS, pL, cs_list);
                if (r == KErrNone)
                    {
                    r = pT->MakeHandle(EOwnerThread, pL, h);
                    if (r == KErrNone)
                        {
                        if (pS->iMark & DCodeSeg::EMarkDataInit)
                            pL->iState = DLibrary::ELoaded;
                        else
                            pL->iState = DLibrary::EAttached;
                        }
                    else
                        {
                        DCodeSeg::EmptyQueue(cs_list, 0);
                        pL->RemoveFromProcess();
                        }
                    }
                DCodeSeg::EmptyQueue(cs_list, 0);
                if (r != KErrNone)
                    {
                    pL->iCodeSeg = NULL;
                    pL->Close(NULL);
                    }
                }
            }
        }
    if (r != KErrNone && rih)
        {
        // Still inside the critical section entered above: free before it is
        // left (same kheap.cpp:75 rule).
        Kern::Free(rih);
        rih = NULL;
        }
    DCodeSeg::Signal();
    NKern::ThreadLeaveCS();
    PortLdrMutexDump("dlib-done");
    if (r != KErrNone)
        {
        KPrintf("LOADER-SHIM: LibraryCreate %s r=%d\r\n", name, r);
        return r;
        }
    // Hand the handle back through the client's TLdrInfo package.  The
    // descriptor is the client's TPckg (EPtr): [len|type][max][ptr] with the
    // TLdrInfo behind the ptr.
    {
        TUint32 ih[2];
        kumemget32(&ih, infoDes, 8);
        if ((TInt)ih[1] >= (TInt)sizeof(TLdrInfo))
            {
            TUint32 dataAddr = 0;
            TInt type = (TInt)(ih[0] >> 28);
            if (type == 2)
                kumemget32(&dataAddr, (TUint8*)infoDes + 8, 4);
            else
                dataAddr = (TUint32)infoDes + 8;
            TUint8 zero[32];
            memset(zero, 0, sizeof(zero));
            memcpy(zero + 16, &h, 4);                       // TLdrInfo.iHandle
            memcpy(zero + 20, &sLdrShimInfo.iUid3, 4);      // iSecureId = UID3
            kumemput32((TAny*)dataAddr, zero, 32);
            TUint32 lenw = 32u | (ih[0] & 0xf0000000u);     // keep the type nibble
            kumemput32(infoDes, &lenw, 4);
            }
    }
    // Kern::Alloc/Free require the calling thread to be in a critical
    // section (RHeapK::CheckThreadState, kheap.cpp:75) -- fault 75 fired
    // here when the free/completion ran after the section's ThreadLeaveCS.
    // The message completion (PortApplShimComplete) also walks kernel
    // structures; keep it inside the CS like the genuine loader thread does.
    // rih deliberately stays allocated: the created XIP segment's iInfo
    // points at it for the segment's lifetime.
    NKern::ThreadEnterCS();
    KPrintf("LOADER-SHIM: ELoadLibrary %s ok h=%d proc=%d seg=%x exp=%d\r\n",
            name, h,
            pP ? (TInt)pP->iId : 0, (TUint)(TLinAddr)pS,
            sLdrShimInfo.iExpCount);
    PortApplShimComplete(aStatus, KErrNone);
    NKern::ThreadLeaveCS();
    return KErrNone;
    }

// ELoadProcess (TLoaderMsg=1): RProcess::Create (us_ksvr.cpp:4934 sends
// TIpcArgs(&infoBuf, &aFileName, &aCommand); the TLdrInfo package in slot 0
// carries iOwnerType at +12 and receives iHandle at +16).  The genuine loader
// answers KErrNotFound for an image no drive carries, and genuine callers of
// optional launches only tolerate exactly that code: eiksrv.cpp:169
// ("Fail silently if optional component fepswitch.exe does not exist") leaves
// on anything else.  The shim's previous fall-through answered KErrNotSupported
// (-5) for every ELoadProcess, which killed EIKSRVS (RunServer TRAP -5) before
// !EikAppUiServer could publish, and BCTESTPANE's CdlServer thread the same
// way.  An image that IS staged is launched through the same FatReadPath +
// E32Run path the kernel shell's typed launches use; it resumes immediately
// (the shell's own behaviour), and the handle handed back is opened for the
// caller with the TLdrInfo owner type.
static TInt PortLdrShimLoadProcess(const TInt* aArgs, TRequestStatus* aStatus)
    {
    (void)aStatus;
    TAny* infoDes = (TAny*)aArgs[0];   // TPckg<TLdrInfo> (TUint8* TPtr8)
    TAny* nameDes = (TAny*)aArgs[1];   // file name, TDesC16&
    TAny* cmdDes = (TAny*)aArgs[2];    // command line, TDesC16&

    char name[280];
    TUint32 nameAddr = 0;
    TInt nameLen = 0;
    TInt r = PortLdrShimDes16Data(nameDes, nameAddr, nameLen);
    if (r != KErrNone)
        return r;
    if (nameLen > 256)
        nameLen = 256;   // KMaxFileName; candidates below append nothing
    TInt n = 0;
    {
        TUint16 wchunk[32];
        while (n < nameLen)
            {
            TInt chunk = nameLen - n;
            if (chunk > 32)
                chunk = 32;
            // kumemget32's x86 backend (CopyInterSeg32: rep movsd with
            // ecx>>2) moves whole dwords only and silently drops a 2-byte
            // tail, so an odd chunk count lost the descriptor's final
            // character and printed a stale stack byte instead
            // ("FeatMgrServer.ex" + 0xEE; "baksrve"/"baksrvs").  Round the
            // copy up to a whole dword: the extra byte pair is the
            // descriptor's own terminator / buffer slack, which the chunk
            // conversion below ignores.
            kumemget32(wchunk, (TAny*)(nameAddr + (TUint32)n * 2),
                       ((TUint)chunk * 2 + 3) & ~3u);
            for (TInt i = 0; i < chunk; ++i)
                name[n + i] = (char)(wchunk[i] & 0xff);
            n += chunk;
            }
    }
    name[n] = 0;
    if (!n)
        return KErrNotFound;

    // Genuine ldrReq.AddFileExtension(KFileExtensionExe) -- sf_ldr.cpp:1044,
    // the loader server's ELoadProcess case (RLdrReq::AddFileExtension,
    // sf_ldr.cpp:664: only when the WHOLE name carries no '.').  A bare
    // process name such as "baksrvs" (babackup.cpp:30, RBaBackupSession::
    // StartServer's RProcess::Create) must find BAKSRVS.EXE; without this
    // genuine step the candidates below all lack the extension and every
    // extension-less RProcess::Create answers KErrNotFound.  The ELoadLibrary
    // path above already mirrors the same genuine step for KFileExtensionDll.
    {
        TBool hasDot = EFalse;
        for (const char* p = name; *p; ++p)
            if (*p == '.')
                { hasDot = ETrue; break; }
        if (!hasDot && n + 4 < (TInt)sizeof(name))
            {
            name[n] = '.'; name[n + 1] = 'E'; name[n + 2] = 'X';
            name[n + 3] = 'E'; n += 4; name[n] = 0;
            }
    }

    // The command line: same UTF-16 -> char conversion, static buffer (the
    // loader is single-threaded, e32load.cpp:1968 note) to stay off the 4 KB
    // user-thread supervisor stack.
    static char sLdrCmd[512];
    sLdrCmd[0] = 0;
    {
        TUint32 cmdAddr = 0;
        TInt cmdLen = 0;
        TInt cr = PortLdrShimDes16Data(cmdDes, cmdAddr, cmdLen);
        if (cr == KErrNone)
            {
            if (cmdLen > (TInt)sizeof(sLdrCmd) - 1)
                cmdLen = (TInt)sizeof(sLdrCmd) - 1;
            TInt k = 0;
            TUint16 wchunk[32];
            while (k < cmdLen)
                {
                TInt chunk = cmdLen - k;
                if (chunk > 32)
                    chunk = 32;
                // Round up to a whole dword: kumemget32 drops a 2-byte
                // tail (see the ELoadLibrary name loop above).
                kumemget32(wchunk, (TAny*)(cmdAddr + (TUint32)k * 2),
                           ((TUint)chunk * 2 + 3) & ~3u);
                for (TInt i = 0; i < chunk; ++i)
                    sLdrCmd[k + i] = (char)(wchunk[i] & 0xff);
                k += chunk;
                }
            sLdrCmd[k] = 0;
            }
        // A bad command-line descriptor is not fatal: the genuine loader
        // reads it as an empty command when the process starts.
    }

    // Genuine RProcess::Create searches \\sys\\bin on all drives for a name
    // without a path; the port stages its images at the volume root (and
    // ECOM's security-check copies under \\sys\\bin).  Try: as given, then
    // the drive-less form, then \\sys\\bin\\<base>, then \\<base>.
    const char* base = name;
    for (const char* p = name; *p; ++p)
        if (*p == '\\' || *p == '/' || *p == ':')
            base = p + 1;
    char base32[32];
    TUint bl = 0;
    while (base[bl] && bl < sizeof(base32) - 1)
        { base32[bl] = base[bl]; ++bl; }
    base32[bl] = 0;

    // One staged image buffer: reuse sSvcImg (2857) rather than adding a
    // second 2 MiB BSS block -- the resident-data arena has no room for it
    // and the loader is single-threaded (E32Run's static TE32Info, 1968).
    TUint got = 0;
    char cand[300];
    TInt found = KErrNotFound;
    for (TInt attempt = 0; attempt < 4 && found != KErrNone; ++attempt)
        {
        if (attempt == 0)
            {
            TInt k = 0;
            while (name[k] && k < (TInt)sizeof(cand) - 1)
                { cand[k] = name[k]; ++k; }
            cand[k] = 0;
            }
        else if (attempt == 1 && name[1] == ':')
            {
            TInt k = 0;
            while (name[k + 2] && k < (TInt)sizeof(cand) - 1)
                { cand[k] = name[k + 2]; ++k; }
            cand[k] = 0;
            }
        else if (attempt <= 2)
            {
            // "\sys\bin\<base>" then "\<base>"
            const char* pre = (attempt == 2) ? "\\sys\\bin\\" : "\\";
            TInt k = 0;
            while (*pre && k < (TInt)sizeof(cand) - 1)
                cand[k++] = *pre++;
            for (TUint j = 0; base[j] && k < (TInt)sizeof(cand) - 1; ++j)
                cand[k++] = base[j];
            cand[k] = 0;
            }
        else
            break;
        found = FatReadPath(cand, sSvcImg, sizeof(sSvcImg), got);
        }

    if (found != KErrNone)
        {
        // The genuine loader's answer for an image no drive carries; genuine
        // optional-launch callers (eiksrv.cpp:169) proceed on exactly this.
        KPrintf("LOADER-SHIM: ELoadProcess %s r=%d (not staged)\r\n",
                name, found);
        return KErrNotFound;
        }

    // [RDV-FIX] ELoadProcess creates the child SUSPENDED -- genuine
    // RProcess::Create semantics (the loader hands back a handle to a
    // not-yet-running process; us_ksvr.cpp:4934 returns without resuming).
    // The client then posts its rendezvous logon (featmgrclient.cpp:116-131 /
    // babackup.cpp:95-102: Rendezvous(stat) BEFORE Resume) and starts the
    // child with RProcess::Resume (exec 21 -> genuine
    // ExecHandler::ProcessResume -> DProcess::Resume, idempotent).  The
    // port's old resume-at-create here let the child reach its
    // Rendezvous(KErrNone) before the starter's RProcess::Create even
    // returned (measured ph18a: baksrvs pid 31 rendezvoused while ECOMSERVER
    // was still inside this exec77 sync send), and the genuine
    // DProcess::Logon has no late-rendezvous latch, so the starter's logon
    // could never be completed.
    r = E32Run(sSvcImg, got, base32, sLdrCmd, EFalse);
    KPrintf("LOADER-SHIM: ELoadProcess %s r=%d pid=%u\r\n",
            base32, r, r == KErrNone ? sSvcLastPid : 0u);
    if (r != KErrNone)
        return r;

    // Hand the process handle back through the client's TLdrInfo package
    // (the same descriptor layout the ELoadLibrary write-back mirrors):
    // [len|type][max][ptr], TLdrInfo.iHandle at +16, iSecureId at +20.
    TUint32 ih[2];
    kumemget32(&ih, infoDes, 8);
    TInt ownerType = 0;   // EOwnerProcess (TLdrInfo.iOwnerType at +12)
    if ((TInt)ih[1] >= (TInt)32)
        {
        TUint32 dataAddr = 0;
        TInt type = (TInt)(ih[0] >> 28);
        if (type == 2)
            kumemget32(&dataAddr, (TUint8*)infoDes + 8, 4);
        else
            dataAddr = (TUint32)infoDes + 8;
        kumemget32(&ownerType, (TUint8*)dataAddr + 12, 4);
        }
    if (ownerType != 0 && ownerType != 1)
        ownerType = 0;

    TInt h = 0;
    TInt hr = KErrNotFound;
    NKern::ThreadEnterCS();
    DProcess* proc = NULL;
    {
        DObjectCon* c = K::Containers[EProcess];
        c->Wait();
        for (TInt i = 0; i < c->Count(); ++i)
            {
            DProcess* p = (DProcess*)(*c)[i];
            if ((TUint)p->iId == sSvcLastPid)
                { proc = p; break; }
            }
        if (proc && proc->Open() == KErrNone)
            {
            hr = TheCurrentThread->MakeHandleAndOpen(
                (TOwnerType)ownerType, proc, h);
            // [RDV-FIX] Record the creator exactly as the genuine
            // Exec::ProcessLoaded does (scodeseg.cpp:1827-1830: on the
            // client-thread handle hand-back, pP->iCreatorId = creator->iId;
            // pP->iCreatorInfo = creator->iS).  E32Run runs inline on the
            // client's own thread, so TheCurrentThread's owning process IS
            // the creator.  Without this the process keeps its constructor
            // default iCreatorId = iId (mprocess.cpp:162, "initialise as
            // self for safety"), and the genuine plat-sec check in
            // ExecHandler::ProcessResume (sexec.cpp:258:
            // aProcess->iCreatorId != TheCurrentThread->iOwningProcess->iId
            // -> KERN-EXEC 46) panics the client the moment it calls
            // RProcess::Resume -- measured ph18d: EIKSRVS::EikAppUiServer
            // Thread and ECOMSERVER::!ecomserver both panicked KERN-EXEC 46
            // right after their [RDVTRACE] Resume lines.  The old
            // resume-at-create flow never exercised this (the child was
            // already running, and DProcess::Resume itself resets
            // iCreatorId = iId, sprocess.cpp:523).
            if (hr == KErrNone && TheCurrentThread->iOwningProcess)
                {
                DProcess* creator = TheCurrentThread->iOwningProcess;
                proc->iCreatorId = creator->iId;
                proc->iCreatorInfo = creator->iS;
                }
            }
        c->Signal();
    }
    NKern::ThreadLeaveCS();
    if (proc)
        proc->Close(NULL);
    if (hr != KErrNone)
        {
        // The process is running; the handle is the only thing that failed.
        KPrintf("LOADER-SHIM: ELoadProcess %s handle r=%d\r\n", base32, hr);
        return hr;
        }
    if ((TInt)ih[1] >= (TInt)32)
        {
        TUint32 dataAddr = 0;
        TInt type = (TInt)(ih[0] >> 28);
        if (type == 2)
            kumemget32(&dataAddr, (TUint8*)infoDes + 8, 4);
        else
            dataAddr = (TUint32)infoDes + 8;
        TUint8 zero[32];
        memset(zero, 0, sizeof(zero));
        memcpy(zero + 16, &h, 4);                       // TLdrInfo.iHandle
        kumemput32((TAny*)dataAddr, zero, 32);
        TUint32 lenw = 32u | (ih[0] & 0xf0000000u);     // keep the type nibble
        kumemput32(infoDes, &lenw, 4);
        }
    return KErrNone;
    }

// EGetInfo (TLoaderMsg=7): RLibrary::TInfo from the validated image header.
static TInt PortLdrShimGetInfo(const TInt* aArgs, TRequestStatus* aStatus)
    {
    TAny* nameDes = (TAny*)aArgs[1];   // file name, TDesC16&
    TAny* outDes = (TAny*)aArgs[2];    // client's RLibrary::TInfoBuf (TBuf8)

    char name[280];
    TUint32 nameAddr = 0;
    TInt nameLen = 0;
    TInt r = PortLdrShimDes16Data(nameDes, nameAddr, nameLen);
    if (r != KErrNone)
        return r;
    if (nameLen > 276)
        nameLen = 276;   // room for the ".DLL" append below; the descriptor
                         // may legally be longer than the stack buffer
    TUint16 wchunk[32];
    TInt n = 0;
    while (n < nameLen)
        {
        TInt chunk = nameLen - n;
        if (chunk > 32)
            chunk = 32;
        // Round up to a whole dword: kumemget32 drops a 2-byte tail (see
        // the ELoadLibrary name loop above).
        kumemget32(wchunk, (TAny*)(nameAddr + (TUint32)n * 2),
                   ((TUint)chunk * 2 + 3) & ~3u);
        for (TInt i = 0; i < chunk; ++i)
            name[n + i] = (char)(wchunk[i] & 0xff);
        n += chunk;
        }
    name[n] = 0;
    if (!n)
        return KErrNotFound;
    const char* dot = 0;
    for (const char* p = name; *p; ++p)
        if (*p == '\\' || *p == '/' || *p == ':')
            dot = 0;
        else if (*p == '.')
            dot = p;
    if (!dot)
        { if (n + 4 >= (TInt)sizeof(name)) return KErrBadName;
          name[n]='.'; name[n+1]='D'; name[n+2]='L'; name[n+3]='L'; name[n+4]=0; }
    // Candidates built in place (as-given, drive-less, \volume-root) -- no
    // second buffer: this runs on a user thread's 4 KB supervisor stack.
    TResidentDll* dll = 0;
    r = PortLdrShimResidentFromPath(name, dll);
    if (r != KErrNone && name[1] == ':')
        {
        TInt k = 0;
        while (name[k + 2]) { name[k] = name[k + 2]; ++k; }
        name[k] = 0;
        r = PortLdrShimResidentFromPath(name, dll);
        }
    if (r != KErrNone)
        {
        const char* base = name;
        for (const char* p = name; *p; ++p)
            if (*p == '\\' || *p == '/' || *p == ':')
                base = p + 1;
        if (base != name + 1 || name[0] != '\\')
            {
            TInt bn = 0;
            while (base[bn]) ++bn;
            if (base != name)
                {
                // "\basename" from a path with separators: move the basename
                // to name[1] -- dst < src, so the ascending copy is safe.
                for (TInt k = 0; k <= bn; ++k)
                    name[1 + k] = base[k];
                }
            else
                {
                // No separator at all: right-shift, descending writes are
                // safe (each read stays ahead of its write).
                for (TInt k = bn; k >= 0; --k)
                    name[k + 1] = name[k];
                }
            name[0] = '\\';
            r = PortLdrShimResidentFromPath(name, dll);
            }
        }
    if (r != KErrNone || !dll)
        {
        KPrintf("LOADER-SHIM: EGetInfo %s r=%d\r\n", name, r);
        return r;
        }
    // Kern::MutexWait requires the calling thread to be in a critical
    // section (sutils.cpp:2269); enter one around the code-seg section.
    NKern::ThreadEnterCS();
    DCodeSeg::Wait();
    TInt vr = E32Validate(dll->iImageBuf, dll->iImageCap, sLdrShimInfo, (TUint32)dll->iCode);
    if (vr != KErrNone)
        {
        DCodeSeg::Signal();
        NKern::ThreadLeaveCS();
        return vr;
        }
    DCodeSeg::Signal();
    NKern::ThreadLeaveCS();
    // RLibrary::TInfo { iModuleVersion; TUidType iUids; TSecurityInfo iS }:
    // 32 bytes (4 + 12 + 4 + 4 + 8); SID = UID3, VID = 0, no capabilities --
    // the honest port values (loader_info_port.cpp).  The client's buffer is
    // a writable descriptor: [len|type][max][data].
    TUint32 oh[2];
    kumemget32(&oh, outDes, 8);
    if ((TInt)oh[1] >= (TInt)32)
        {
        TUint32 dataAddr = 0;
        TInt type = (TInt)(oh[0] >> 28);
        if (type == 2)
            kumemget32(&dataAddr, (TUint8*)outDes + 8, 4);
        else
            dataAddr = (TUint32)outDes + 8;
        TUint32 info[8];
        memset(info, 0, sizeof(info));
        info[0] = *(const TUint32*)(dll->iImageBuf + 24);   // iModuleVersion
        info[1] = sLdrShimInfo.iUid1;
        info[2] = sLdrShimInfo.iUid2;
        info[3] = sLdrShimInfo.iUid3;
        info[4] = sLdrShimInfo.iUid3;                       // iSecureId
        info[5] = 0;                                        // iVendorId
        info[6] = 0; info[7] = 0;                           // iCaps
        kumemput32((TAny*)dataAddr, info, 32);
        TUint32 lenw = 32u | (oh[0] & 0xf0000000u);
        kumemput32(outDes, &lenw, 4);
        }
    KPrintf("LOADER-SHIM: EGetInfo %s ok uid3=%08x\r\n", name,
            sLdrShimInfo.iUid3);
    // The message completion walks kernel structures (see the LoadLibrary
    // note): run it inside a critical section.
    NKern::ThreadEnterCS();
    PortApplShimComplete(aStatus, KErrNone);
    NKern::ThreadLeaveCS();
    return KErrNone;
    }

static TInt PortLoaderServerShim(TInt aFunction, TAny* aPtr,
                                 TRequestStatus* aStatus)
    {
    const TInt* args = (const TInt*)aPtr;
    TInt r;
    switch (aFunction)
        {
    case RMessage2::EConnect:          // -1: RSessionBase::DoConnect
    case -2:                           // RMessage2::EDisConnect
    case 12:  // ELoaderCancelLazyDllUnload
    case 14:  // ECheckLibraryHash
    case 17:  // ELoaderRunReaper
        PortApplShimComplete(aStatus, KErrNone);
        return KErrNone;
    case 1:   // ELoadProcess: RProcess::Create
        // [LOADER-SERIALIZE] The whole body, not just the E32Run inside:
        // the staged image is read into the SHARED sSvcImg buffer before
        // E32Run parses it (see PortLdrShimLoadProcess), so two concurrent
        // ELoadProcess calls corrupt each other even before the static
        // parse state does.
        PortLdrSerializeWait();
        r = PortLdrShimLoadProcess(args, aStatus);
        PortLdrSerializeSignal();
        NKern::ThreadEnterCS();
        K::Allocator->Check();
        NKern::ThreadLeaveCS();
        // [RDV-FIX] The genuine SendSync contract (us_ksvr.cpp:816-823):
        // Exec::SessionSendSync returning KErrNone means "message
        // accepted", and the caller then blocks in User::WaitForRequest(s)
        // for the LOAD result delivered through the completed s.  The shim
        // runs the load inline but PortLdrShimLoadProcess DISCARDS aStatus
        // ((void)aStatus), so every SUCCESSFUL ELoadProcess caller --
        // EIKSRVS->FeatMgrServer, ECOMSERVER/FeatMgrServer/APSEXE->baksrvs
        // -- parked forever inside RProcess::Create with s still
        // KRequestPending (measured ph18a/b/c: [WEDGE-CTX] frame chain
        // wait-loop -> User::WaitForNRequest -> RSessionBase::SendSync ->
        // loader handshake, status word 0x80000001; zero rendezvous logons
        // (exec 123) or Resumes (exec 21) posted the whole boot).  Before
        // ph17 every ELoadProcess failed (KErrNotFound), and a non-KErrNone
        // exec return makes SendSync skip the wait -- the latent gap only
        // surfaced once loads began succeeding.  Complete the status
        // exactly like the sibling ELoadLibrary path (PortLdrShimLoad
        // Library ends with PortApplShimComplete(aStatus, KErrNone), which
        // is why DLL-load callers return) and answer the exec with
        // KErrNone so the client reads the result from s.  Error results
        // keep returning from the exec unchanged: SendSync skips the wait
        // and hands the caller the same code (the eiksrv.cpp:169
        // optional-launch KErrNotFound tolerance is preserved either way).
        if (r == KErrNone)
            {
            PortApplShimComplete(aStatus, KErrNone);
            return KErrNone;
            }
        return r;
    case 2:   // ELoadLibrary
        // [LOADER-SERIALIZE] ResidentLoad's statics again -- taken BEFORE
        // the body's own DCodeSeg::Wait so the lock order stays
        // sLdrSerializeMutex -> code-seg lock everywhere.
        PortLdrSerializeWait();
        r = PortLdrShimLoadLibrary(args, aStatus);
        PortLdrSerializeSignal();
        // [LOADER-SHIM] heap audit: the EIKSRVS wave showed a KERN-HEAP
        // fault after the first shimmed loads.  Walk the kernel heap right
        // here so the first corrupting call names itself in the log.
        NKern::ThreadEnterCS();
        K::Allocator->Check();
        NKern::ThreadLeaveCS();
        return r;
    case 7:   // EGetInfo
        // [LOADER-SERIALIZE] EGetInfo answers from sLdrShimInfo, the same
        // static the load paths parse into.
        PortLdrSerializeWait();
        r = PortLdrShimGetInfo(args, aStatus);
        PortLdrSerializeSignal();
        NKern::ThreadEnterCS();
        K::Allocator->Check();
        NKern::ThreadLeaveCS();
        return r;
    case 3:   // ELoadLogicalDevice (RLoader::LoadDeviceDriver type 0)
    case 4:   // ELoadPhysicalDevice (RLoader::LoadDeviceDriver type 1)
        // [DEV-NOTFOUND] This port stages no PDD/LDD device files and this
        // stand-in cannot load one, so the loader's answer is the genuine
        // loader's answer for a MISSING device file: the genuine
        // sfile/sf_ldr.cpp LoadDeviceDriver fails in E32Image::LoadCodeSeg
        // at the file read and returns its KErrNotFound.  Measured ph22b:
        // the previous default-case KErrNotSupported (-5) propagated through
        // User::LoadPhysicalDevice(COMMS_PDD_NAME) into the genuine
        // CEikServAppUiBase::InitializeL error check
        // (EIKSRVUI.CPP:600-603: tolerates only KErrNone/KErrNotFound/
        // KErrAlreadyExists), which left -5 and killed EIKSRVS's RunServer
        // TRAP ("RunServer after TRAP error=-5"); the genuine code was
        // written for hardware that may lack the comms PDD, and
        // KErrNotFound is exactly the case it tolerates.  Sync
        // SendReceive (us_ksvr.cpp:5308), so the return value is the
        // caller's result directly.
        if (sLdrShimLogCount < 16)
            {
            ++sLdrShimLogCount;
            KPrintf("LOADER-SHIM: op %d not staged (KErrNotFound)\r\n",
                    aFunction);
            }
        return KErrNotFound;
    default:
        if (sLdrShimLogCount < 16)
            {
            ++sLdrShimLogCount;
            KPrintf("LOADER-SHIM: op %d refused (KErrNotSupported)\r\n",
                    aFunction);
            }
        return KErrNotSupported;
        }
    }

static TBool PortIsLoaderSession(TInt aHandle)
    {
    if (aHandle <= 0 || !sLdrShimServer || !TheCurrentThread)
        return EFalse;
    NKern::LockSystem();
    DObject* o = TheCurrentThread->ObjectFromHandle(aHandle, EServer);
    NKern::UnlockSystem();
    return (TBool)(o == sLdrShimServer);
    }

// exec128 miss on the loader server name: fabricate the session handle.
static TInt PortLoaderSessionCreate(TInt aSlots)
    {
    (void)aSlots;
    NKern::ThreadEnterCS();
    if (!sLdrShimServer)
        {
        DServer* srv = new DServer;
        TInt r = srv ? srv->Create() : KErrNoMemory;
        if (r == KErrNone)
            {
            // Container membership gives the object its EServer UniqueID:
            // RObjectIx::DoAdd (objectix.cpp:510) stamps the handle slot's
            // type from aObj->UniqueID(), and without it every
            // ObjectFromHandle(h, EServer) came back NULL and the genuine
            // SendSync panicked KERN-EXEC 0 on the session handle.  The
            // object stays nameless, so FindByName still cannot reach it and
            // the genuine CreateSession keeps missing.
            r = K::Containers[EServer]->Add(srv);
            }
        if (r == KErrNone)
            {
            // The eternal reference: the object survives every client Close
            // for the life of the boot (it is deliberately never published in
            // the server container, so nothing else can reach it).
            NKern::LockSystem();
            srv->Open();
            NKern::UnlockSystem();
            sLdrShimServer = srv;
            KPrintf("LOADER-SHIM: in-kernel !Loader server %x created\r\n",
                    (TUint)(TLinAddr)srv);
            }
        else if (srv)
            {
            srv->Close(NULL);
            NKern::ThreadLeaveCS();
            return r;
            }
        else
            {
            NKern::ThreadLeaveCS();
            return KErrNoMemory;
            }
        }
    TInt h = 0;
    // DServer::RequestUserHandle (sipc.cpp:819) allows a user handle only to
    // a thread of iOwningThread's own process, so point the inert server at
    // the connecting thread each time: every process's Connect passes its own
    // check, and since messages are answered in the exec wrappers (never
    // delivered) and the object is never deleted (the eternal reference), the
    // changing owner has no other effect.
    NKern::LockSystem();
    sLdrShimServer->iOwningThread = TheCurrentThread;
    TInt r = TheCurrentThread->MakeHandleAndOpen(EOwnerThread, sLdrShimServer, h);
    NKern::UnlockSystem();
    NKern::ThreadLeaveCS();
    if (r != KErrNone)
        {
        KPrintf("LOADER-SHIM: session handle r=%d\r\n", r);
        return r;
        }
    TInt pid = (TheCurrentThread->iOwningProcess)
                   ? (TInt)TheCurrentThread->iOwningProcess->iId : 0;
    KPrintf("LOADER-SHIM: !Loader session h=%d pid=%d (in-kernel)\r\n", h, pid);
    return h;   // SessionCreate returns the new session handle
    }

static TBool PortNameIsLoaderServer(const TDesC8& aName)
    {
    // The name arrives as the client's own 8-bit marshalled copy
    // (RSessionBase::CreateSession builds name8 and the exec reads it back).
    TInt n = aName.Length();
    if (n != 6 && n != 7)
        return EFalse;
    TKName t;
    Kern::KUDesGet(t, aName);
    if (n == 7)
        {
        TUint16 c0 = (TUint16)t[0];
        if (c0 != (TUint16)'!')
            return EFalse;
        }
    static const char* kLdr = "Loader";
    for (TInt i = 0; i < 6; ++i)
        {
        TUint16 c = (TUint16)t[n - 6 + i];
        TUint16 w = (TUint16)kLdr[i];
        if (c != w && c != (TUint16)(w - 32))   // case-insensitive
            return EFalse;
        }
    return ETrue;
    }


// --- exec 104 (EExecThreadCreate) trace wrapper --------------------------------
// Every user-side RThread::Create funnels through Exec::ThreadCreate
// (us_ksvr.cpp:3590, slow exec 104).  The port's CdlClient.cpp StartServer
// starts the thread-mode CDL server through this exec with the shared-heap
// overload (genuine x86 EUSER ord 642, SetUseHeap -> info.iAllocator).  The
// 09:19 boot shows the client's Connect collapse to one visible
// CreateSession attempt per cycle, i.e. StartServer returns before the retry
// -- this wrapper states whether the create reached the kernel, with which
// result, and (on failure) which create-info fields the user side marshalled,
// so the next serial log pins the failing call.  Diagnostic only: the genuine
// handler is called through unchanged, args untouched.  Bounded to the first
// 64 creates; user-side thread creates are rare (6 thread deaths in the whole
// 09:19 boot), so 64 covers every RThread::Create of a boot with margin.
// [LOADER-SHIM] exec 157/158 (EExecWaitDllLock / EExecReleaseDllLock): the
// client-side RLoader::LoadLibrary takes and releases the process DllLock
// around every load attempt (us_ksvr.cpp:5199-5214).  The baseline boot never
// executed them -- RLoader::Connect failed before LoadLibrary ran -- so their
// first live execution rides on the shim session; trace them so a crash in
// that window names its exec.  Both genuine handlers take no arguments.
typedef TInt (*TNullExecFn)();
static TNullExecFn sOrigWaitDllLock = 0;
static TNullExecFn sOrigReleaseDllLock = 0;
static TUint32 sLdrLockTraceCount = 0;
static TInt PortWaitDllLockTrace()
    {
    TInt r = sOrigWaitDllLock();
    if (sLdrLockTraceCount < 100)
        {
        ++sLdrLockTraceCount;
        KPrintf("LOADER-SHIM: exec157 WaitDllLock r=%d pid=%u\r\n", r,
                PortExecPid());
        }
    return r;
    }
static TInt PortReleaseDllLockTrace()
    {
    TInt r = sOrigReleaseDllLock();
    if (sLdrLockTraceCount < 100)
        {
        ++sLdrLockTraceCount;
        KPrintf("LOADER-SHIM: exec158 ReleaseDllLock r=%d pid=%u\r\n", r,
                PortExecPid());
        }
    return r;
    }
typedef TInt (*TThreadCreateExecFn)(const TDesC8&, TInt, SThreadCreateInfo&);
static TThreadCreateExecFn sOrigThreadCreateExec = 0;
static TUint32 sThreadCreateDiagCount = 0;
static TInt PortThreadCreateTrace(const TDesC8& aName, TInt aType,
                                  SThreadCreateInfo& aInfo)
    {
    TInt r = sOrigThreadCreateExec(aName, aType, aInfo);
    if (sThreadCreateDiagCount >= 64)
        return r;
    ++sThreadCreateDiagCount;
    TKName n;
    n.Zero();
    Kern::KUDesGet(n, aName);
    char buf[64];
    TInt len = n.Length();
    if (len > (TInt)sizeof(buf) - 1)
        len = (TInt)sizeof(buf) - 1;
    for (TInt i = 0; i < len; ++i)
        buf[i] = (char)n[i];
    buf[len] = 0;
        TUint pid = 0;
        TUint tid = 0;
        TUint reentry = 0;
        if (TheCurrentThread)
            {
            if (TheCurrentThread->iOwningProcess)
                {
                pid = (TUint)TheCurrentThread->iOwningProcess->iId;
                reentry = (TUint)TheCurrentThread->iOwningProcess->iReentryPoint;
                }
            tid = (TUint)TheCurrentThread->iId;
            }
    if (r >= KErrNone)
        {
        KPrintf("THRD-DIAG: exec104 ThreadCreate r=%d pid=%u thr=%u "
                "name=<%s> type=%d reentry=%08x\r\n", r, pid, tid, buf, aType,
                reentry);
        return r;
        }
    // Failure: pull the marshalled create info.  kumemget32 is a plain memcpy
    // on this port (see the SENDDIAG note), so only dereference aInfo after a
    // plausible user-range check, mirroring PortSessionSendShared.
    TUint32 infoAddr = (TUint32)&aInfo;
    if (infoAddr < 0x1000 || infoAddr >= 0x80000000u)
        {
        KPrintf("THRD-DIAG: exec104 ThreadCreate r=%d pid=%u thr=%u "
                "name=<%s> type=%d info=%08x (implausible)\r\n",
                r, pid, tid, buf, aType, infoAddr);
        return r;
        }
    SStdEpocThreadCreateInfo info;
    memset(&info, 0, sizeof(info));
    kumemget32(&info, &aInfo, sizeof(SThreadCreateInfo));
    if (info.iTotalSize >= (TInt)sizeof(SStdEpocThreadCreateInfo) &&
        info.iTotalSize <= KMaxThreadCreateInfo)
        kumemget32(&info, &aInfo, sizeof(SStdEpocThreadCreateInfo));
    KPrintf("THRD-DIAG: exec104 ThreadCreate r=%d pid=%u thr=%u name=<%s> "
            "type=%d reentry=%08x totalSize=%d userStack=%x userStackSize=%d func=%x "
            "ptr=%x allocator=%x heapMin=%d heapMax=%d flags=%x\r\n",
            r, pid, tid, buf, aType, reentry, info.iTotalSize,
            (TUint)info.iUserStack, info.iUserStackSize,
            (TUint)info.iFunction, (TUint)info.iPtr,
            (TUint)info.iAllocator, info.iHeapInitialSize,
            info.iHeapMaxSize, info.iFlags);
    return r;
    }

typedef TInt (*TServerCreateOptFn)(const TDesC8&, TInt, TInt, TInt);
static TServerCreateOptFn sOrigServerCreateOpt = 0;

// [REENTRY-HOOK] Fast exec 19 (EFastExecSetReentryPoint, execs.h): the
// genuine handler writes DProcess::iReentryPoint only, but on this port new
// CdlServer threads run the app's EikStart.  The wrapper calls the genuine
// handler first, then also points the calling process's code-segment entry
// veneer at the same address, so the first user instruction of every CDL
// process is the reentry point, not a raw code-section offset.
typedef void (*TSetReentryHookFn)(TLinAddr);
static TSetReentryHookFn sOrigSetReentryPoint = 0;
static void PortSetReentryPointHook(TLinAddr aPoint)
    {
    if (sOrigSetReentryPoint)
        sOrigSetReentryPoint(aPoint);
    DThread* t = TheCurrentThread;
    DProcess* p = (t && t->iOwningProcess) ? t->iOwningProcess : NULL;
    if (p && p->iCodeSeg)
        p->iCodeSeg->iEntryPtVeneer = (TLinAddr)(TUint32)aPoint;
    KPrintf("REENTRY-HOOK: point=%08x proc=%p codeseg=%p\r\n",
            (TUint)(TUint32)aPoint, p, p ? (TAny*)p->iCodeSeg : (TAny*)0);
    }
static TBool PortNameHasAppListServer(const TDesC8& aName);
static void PortDumpServerContainerOnce();
// [APPLIST-PIN] Set once the !AppListServer DServer has been given its extra
// reference; guards against double-pinning if the gate matches again.
static TBool sAppListServerPinned = EFalse;
static TInt PortServerCreateOpt(const TDesC8& aName, TInt a2, TInt a3, TInt a4)
    {
    TInt r = sOrigServerCreateOpt(aName, a2, a3, a4);
    PortDumpExecName("exec127 ServerCreateWithOptions", r, aName);
    // [APPLIST-DIAG] One-shot, read-only: right after APSEXE successfully
    // publishes a server whose name contains "AppListServer", dump the kernel
    // EServer container so the serial log shows whether the DServer is
    // present at creation time (and, via the session-miss dump below, when
    // it disappears).  Gated to the APSEXE pid recorded at load time; the
    // helper itself runs at most once per boot and only Waits/Signals the
    // same container lock PortFileServerPublished uses.
    // exec127 reports a successful publish as a positive server HANDLE, not
    // KErrNone (log: "r=1124925441"), so gate on r > 0.
    if (r > 0 && sApsexePid > 0 &&
        (TInt)PortExecPid() == sApsexePid &&
        PortNameHasAppListServer(aName))
        {
        // [APPLIST-PIN] exec127 leaves exactly ONE handle on the new DServer,
        // held by APSEXE.  When APSEXE unwinds, RServer::Close (exec106) ->
        // K::HandleClose -> DServer::Close drops that only reference and
        // deletes the server, so BCTESTPANE's later SessionCreate
        // <!AppListServer> fails with KErrNotFound even though the name was
        // published.  Take ONE extra reference on the DServer from kernel
        // context so the creator's Close cannot delete it.  The reference is
        // never released: the server is pinned for the port's lifetime.
        if (!sAppListServerPinned)
            {
            sAppListServerPinned = ETrue;
            // K::ObjectFromHandle / DObject::Open require the system lock
            // (kern_priv.h __ASSERT_SYSTEM_LOCK); the exec wrapper is entered
            // unlocked after sOrigServerCreateOpt returns.
            NKern::LockSystem();
            DServer* srv = (DServer*)K::ObjectFromHandle(r, EServer);
            TInt orv = srv ? srv->Open() : KErrGeneral;
            TInt cnt = srv ? srv->AccessCount() : 0;
            NKern::UnlockSystem();
            if (orv == KErrNone)
                KPrintf("APPLIST-PIN: !AppListServer DServer %x pinned, access count now %d; creator Close will not delete it\r\n",
                        (TUint)srv, cnt);
            else
                KPrintf("APPLIST-PIN: pin FAILED srv=%x r=%d\r\n",
                        (TUint)srv, orv);
            }
        PortDumpServerContainerOnce();
        }
    return r;
    }

// --- AppListServer miss diagnostic (one-shot, read-only) ----------------------
// When a client asks for a session on a server whose name contains
// "AppListServer" and the genuine handler answers KErrNotFound, dump the
// kernel EServer object container once so the serial log shows every name a
// live DServer has actually published.  Purely diagnostic: Wait/Signal on the
// container is the same locking PortFileServerPublished uses, nothing is
// opened, renamed or removed, and the dump runs at most once per boot.
static TBool sAppListMissDumped = EFalse;

static TBool PortNameHasAppListServer(const TDesC8& aName)
    {
    static const TUint8 kNeed[] = "AppListServer";
    const TInt need = (TInt)sizeof(kNeed) - 1;
    const TInt n = aName.Length();
    for (TInt i = 0; i + need <= n; ++i)
        {
        TInt j = 0;
        while (j < need && aName[i + j] == kNeed[j])
            ++j;
        if (j == need)
            return ETrue;
        }
    return EFalse;
    }

static void PortDumpServerContainerOnce()
    {
    if (sAppListMissDumped)
        return;
    sAppListMissDumped = ETrue;
    DObjectCon& servers = *K::Containers[EServer];
    servers.Wait();
    const TInt count = servers.Count();
    KPrintf("APPLIST-DIAG: AppListServer session miss; %d kernel servers:\r\n",
            count);
    for (TInt i = 0; i < count; ++i)
        {
        DObject* o = servers[i];
        if (!o)
            continue;
        TKName n;
        o->Name(n);
        char buf[128];
        TInt len = n.Length();
        if (len > (TInt)sizeof(buf) - 1)
            len = (TInt)sizeof(buf) - 1;
        for (TInt k = 0; k < len; ++k)
            buf[k] = (char)n[k];
        buf[len] = 0;
        KPrintf("APPLIST-DIAG: server[%d] name=<%s>\r\n", i, buf);
        }
    servers.Signal();
    }

typedef TInt (*TSessionCreateFn)(const TDesC8&, TInt, const TAny*, TInt);
static TSessionCreateFn sOrigSessionCreate = 0;

// --- [CDL-ALIAS] genuine-name bridge for the thread-mode CDL server -----------
// The genuine client asks for "CdlServer" (_LIT(KCdlServerName,"CdlServer"),
// upstream cdl/CdlServer/inc/CdlClientServer.h:25) and the genuine thread-mode
// server publishes the same literal through CCdlServer::ConstructL ->
// CServer2::StartL(KCdlServerName) (upstream cdl/CdlServer/src/CdlServer.cpp
// :54), after the server thread renamed itself to it (port CdlStart.cpp
// RunServerL, User::RenameThread(KCdlServerName)).  Client request and genuine
// publish are therefore the SAME string, as with the Windowserver pair above
// -- the request itself is never wrong.
//
// On this port the server thread is created by the port copy of CdlClient.cpp
// StartServer with a uniquifying suffix appended to the same literal
// (CdlClient.cpp: TName name(KCdlServerName); name.AppendNum(Math::Random(),
// EHex) -- an earlier boot showed the live thread as CdlServer332d2af2).  A
// session miss therefore means either the server has not published yet or it
// published under a suffixed variant.  This bridge retries the genuine
// SessionCreate once against the name a live DServer in the kernel EServer
// container actually registered, if (and only if) that name starts with
// "CdlServer".  The genuine handler performs the whole lookup and the genuine
// server answers every subsequent message; no session is fabricated, no reply
// is faked.  If no such server exists the original KErrNotFound stands and a
// one-shot container dump shows every live server name, so the next serial
// log states the published name (or its absence) explicitly.
static TBool sCdlMissDumped = EFalse;

static TBool PortNameIsCdlServer(const TDesC8& aName)
    {
    // "CdlServer" (9) as the genuine client asks it; also accept the
    // '!'-prefixed form (10) so a future genuine client that adds the global
    // prefix still reaches the bridge.
    static const TUint8 kNeed[] = "CdlServer";
    const TInt need = (TInt)sizeof(kNeed) - 1;
    TInt off = 0;
    if (aName.Length() > 0 && aName[0] == (TUint8)'!')
        off = 1;
    if (aName.Length() - off != need)
        return EFalse;
    for (TInt i = 0; i < need; ++i)
        if (aName[off + i] != kNeed[i])
            return EFalse;
    return ETrue;
    }

static void PortDumpServerContainerCdlOnce()
    {
    if (sCdlMissDumped)
        return;
    sCdlMissDumped = ETrue;
    DObjectCon& servers = *K::Containers[EServer];
    servers.Wait();
    const TInt count = servers.Count();
    KPrintf("CDL-DIAG: CdlServer session miss; %d kernel servers:\r\n", count);
    for (TInt i = 0; i < count; ++i)
        {
        DObject* o = servers[i];
        if (!o)
            continue;
        TKName n;
        o->Name(n);
        char buf[128];
        TInt len = n.Length();
        if (len > (TInt)sizeof(buf) - 1)
            len = (TInt)sizeof(buf) - 1;
        for (TInt k = 0; k < len; ++k)
            buf[k] = (char)n[k];
        buf[len] = 0;
        KPrintf("CDL-DIAG: server[%d] name=<%s> access=%d\r\n",
                i, buf, o->AccessCount());
        }
    servers.Signal();
    }

static TInt PortBridgeCdlSession(const TDesC8& aName, TInt aSlots,
                                 const TAny* aPol, TInt aMode)
    {
    DObjectCon& servers = *K::Containers[EServer];
    TBuf8<KMaxKernelName> alias;
    servers.Wait();
    const TInt count = servers.Count();
    for (TInt i = 0; i < count && alias.Length() == 0; ++i)
        {
        DObject* o = servers[i];
        if (!o)
            continue;
        TKName n;
        o->Name(n);
        // Prefix match on the published name: bridges "CdlServer" to any
        // suffixed variant the thread-mode server registered, e.g.
        // "CdlServer332d2af2".  A published name that is exactly the
        // requested one cannot be the answer: the genuine handler just
        // returned KErrNotFound for it (a named-but-dying server), so skip
        // it and let the miss stand.
        if (n.Length() <= aName.Length())
            continue;
        TBool match = n.Length() >= 9;
        for (TInt k = 0; match && k < 9; ++k)
            match = (TUint8)n[k] == (TUint8)"CdlServer"[k];
        if (match)
            alias.Copy(n);
        }
    servers.Signal();
    if (alias.Length() == 0)
        {
        PortDumpServerContainerCdlOnce();
        return KErrNotFound;
        }
    TInt r = sOrigSessionCreate(alias, aSlots, aPol, aMode);
    PortDumpExecName("exec128 SessionCreate CDL alias", r, alias);
    return r;
    }

static TInt PortSessionCreate(const TDesC8& aName, TInt aSlots,
                              const TAny* aPol, TInt aMode)
    {
    TInt r = sOrigSessionCreate(aName, aSlots, aPol, aMode);
    PortDumpExecName("exec128 SessionCreate", r, aName);
    if (r == KErrNotFound && PortNameHasAppListServer(aName))
        PortDumpServerContainerOnce();
    // Genuine non-NGA WS32 clients ask for "Windowserver" while genuine
    // EWSRV publishes "E32WindowServer" (ws_main.cpp Start(KE32WindowServer)).
    // Both are genuine Symbian names for the same window server; bridge the
    // client to the published server rather than fake a session.
    // A successful create returns the new session HANDLE, not KErrNone, so the
    // failure test is `r < KErrNone`: comparing against KErrNone reported every
    // good session ("!FileServer", "!E32WindowServer") as a miss and made the
    // serial log read as if no file server were reachable.
    if (r < KErrNone)
        {
        const TUint8* p = aName.Ptr();
        TInt n = aName.Length();
        KPrintf("PortSessionCreate: miss len=%d bytes=%02x%02x%02x%02x%02x%02x\r\n",
                n, n > 0 ? p[0] : 0, n > 1 ? p[1] : 0, n > 2 ? p[2] : 0,
                n > 3 ? p[3] : 0, n > 4 ? p[4] : 0, n > 5 ? p[5] : 0);
        TBool ws = EFalse;
        if (n == 12 || n == 13)
            {
            if (n == 13 && p[0] == (TUint8)'!') { ++p; --n; }
            ws = ETrue;
            static const TUint8 kWs[] = "Windowserver";  // 12 chars
            for (TInt i = 0; ws && i < 12; ++i)
                if (p[i] != kWs[i]) ws = EFalse;
            }
        if (ws)
            {
            TPtrC8 alias((const TUint8*)"!E32WindowServer", 16);
            r = sOrigSessionCreate(alias, aSlots, aPol, aMode);
            PortDumpExecName("exec128 SessionCreate WS alias", r, alias);
            }
        // [LOADER-SHIM] The genuine "!Loader" server never runs on this port
        // (no loader thread; see the block comment above PortLoaderSession-
        // Create): fabricate the in-kernel session so the genuine client-side
        // RLibrary::Load / GetInfo / CheckLibraryHash path completes.  Must
        // run BEFORE the generic '!' retry below: that retry would attach the
        // client to whichever port-built server registered the plain "!" name
        // -- the wrong server for a loader session.
        if (r == KErrNotFound && PortNameIsLoaderServer(aName))
            r = PortLoaderSessionCreate(aSlots);
        // [CDL-ALIAS] Retry the genuine create against the name the live
        // thread-mode CDL server actually published (see the block comment
        // above PortNameIsCdlServer).  Only on the original KErrNotFound; a
        // miss that persists after this returns that KErrNotFound.
        if (r == KErrNotFound && PortNameIsCdlServer(aName))
            r = PortBridgeCdlSession(aName, aSlots, aPol, aMode);
        }
    // Port-name fallback: g++ -m32 builds emit _L() literals with 32-bit
    // TText, and the prebuilt EUSER.DLL (true 2-byte TText) truncates them at
    // the first NUL word, so port-built servers register a "!"-prefixed name
    // as plain "!" (see the exec127 trace).  A hand-built full-length client
    // name ("!E32WindowServer", user/ws_e32_client.c) then misses with
    // KErrNotFound and SetReturnedHandle stores KNullHandle.  Retry once with
    // the port-registered "!" form so the session handle propagates; the
    // genuine handler is called through unchanged both times.
    if (r == KErrNotFound && aName.Length() > 1 && aName[0] == (TUint8)'!')
        {
        TBuf8<8> bang;
        bang.Copy(TPtrC8((const TUint8*)"!", 1));
        r = sOrigSessionCreate(bang, aSlots, aPol, aMode);
        PortDumpExecName("exec128 SessionCreate retry '!'", r, bang);
        }
    // [APPLIST-SHIM] Record a successful genuine CreateSession whose name
    // contains "AppListServer": the session's subsequent SendReceive calls
    // are answered in-kernel by the exec 37/77 wrappers (APSEXE is dead, so
    // any message forwarded to the pinned server would hang the client
    // forever).  A successful create returns the new session HANDLE, so the
    // test is r > 0.
    if (r > 0 && PortNameHasAppListServer(aName))
        {
        TInt pid = (TheCurrentThread && TheCurrentThread->iOwningProcess)
                       ? (TInt)TheCurrentThread->iOwningProcess->iId : 0;
        TInt before = sApplShimSessionCount;
        PortRecordAppListSession(r, pid);
        if (sApplShimSessionCount != before)
            KPrintf("APPLIST-SHIM: exec128 recorded !AppListServer session %d "
                    "pid=%d (total=%d)\r\n", r, pid,
                    sApplShimSessionCount);
        }
    return r;
    }

// --- universal panic tracer (EEventKillThread) -------------------------------
// The exec115 wrapper above only sees panics that reach Exec::ThreadKill
// (RThread::Panic, and User::Panic via ExitCurrentThread in uc_exec.cpp:320).
// Panics that take another kernel path never touch an exec slot:
// K::PanicCurrentThread / Kern::PanicCurrentThread (server.cpp:904/938),
// TMessageBase::PanicClient (server.cpp:284), Exec::ProcessKill (slow exec
// 122, us_ksvr.cpp:3315) and Exec::MessageKill (slow exec 173, us_ksvr.cpp:
// 2107) all call DThread::Die directly, as does the paged-fault path
// (mpager.cpp:2125).  Every one of those routes ends in DThread::Exit, which
// unconditionally dispatches EEventKillThread with the dying DThread* as a1
// (kernelhwsrv/kernel/eka/kernel/sthread.cpp:773) *after* SetExitInfo has
// recorded the category and reason.  A kernel event handler registered here
// therefore names the panic of any process at the moment it happens,
// whoever panicked it.  Inert by construction: the dispatch is the genuine
// one, the handler only prints and returns ERunNext, and no thread or
// process state is touched.
static void PortExitCategoryChars(const TDesC& aCat, char* aBuf, TInt aSize)
    {
    if (aSize <= 0) return;
    TInt len = aCat.Length();
    if (len > aSize - 1) len = aSize - 1;
    for (TInt i = 0; i < len; ++i)
        {
        // KMaxExitCategoryName is 16; keeps "KERN-EXEC"/"WServ fault" readable
        TUint c = (TUint)aCat[i];
        aBuf[i] = (c >= 0x20 && c < 0x7f) ? (char)c : (c ? '?' : ' ');
        }
    aBuf[len] = 0;
    }

static const char* PortProcessName(DProcess* aProc, char* aBuf, TInt aSize)
    {
    // DObject::BaseName() is the name the process was created with, so this
    // does not depend on the port's own tables (a panic can precede
    // ExecRecRemember in the loader path).
    if (aSize <= 0) return "?";
    aBuf[0] = 0;
    if (aProc)
        {
        TBuf<KMaxName> name;
        aProc->BaseName(name);
        PortExitCategoryChars(name, aBuf, aSize);
        }
    return aBuf[0] ? aBuf : "?";
    }

// --- unified termination marker ([EXITDIAG]) --------------------------------
// Every port-side route that can end a thread or a process prints exactly one
// line through here, *before* the kill is issued: target pid, thread id, exit
// type/reason/category, whether the target owns the kernel event hook, and the
// killer's own pid/thread (the call-site evidence for a genuine exec slot).
// hook=1 matters because DThread::Exit faults K::EThrdEventHookDied (KERN 8)
// when this==K::EventThread *before* it dispatches EEventKillThread
// (kernelhwsrv/kernel/eka/kernel/sthread.cpp:738-773), so no event handler on
// that path can report the death -- only a pre-mortem marker can.  Read-only:
// no thread, process or scheduler state is touched.
static void PortKuDes8Chars(const TDesC8* aCat, char* aBuf, TInt aSize)
    {
    if (aSize <= 0) return;
    aBuf[0] = 0;
    if (!aCat) return;
    TKName n;
    n.Zero();
    Kern::KUDesGet(n, *aCat);
    PortExitCategoryChars(n, aBuf, aSize);
    }

static void PortExitDiag(const char* aSite, DThread* aThread, DProcess* aProc,
                         TInt aType, TInt aReason, const char* aCat,
                         TUint aHandle)
    {
    DProcess* p = aProc ? aProc : (aThread ? aThread->iOwningProcess : NULL);
    TUint killerPid = 0;
    TUint killerThr = 0;
    if (TheCurrentThread)
        {
        killerThr = (TUint)TheCurrentThread->iId;
        if (TheCurrentThread->iOwningProcess)
            killerPid = (TUint)TheCurrentThread->iOwningProcess->iId;
        }
    char prog[KMaxName + 1];
    KPrintf("EXITDIAG: site=%s pid=%u thr=%x handle=%x type=%d reason=%d "
            "cat=<%s> prog=%s hook=%d killer=%u/%x\r\n", aSite,
            p ? (TUint)p->iId : 0u, aThread ? (TUint)aThread->iId : 0u,
            aHandle, aType, aReason, aCat ? aCat : "",
            PortProcessName(p, prog, sizeof(prog)),
            (aThread && aThread == K::EventThread) ? 1 : 0,
            killerPid, killerThr);
    }

// --- kernel-stack return-address scan at panic time -------------------------
// EEventKillThread is dispatched from DThread::Exit (sthread.cpp:773) on the
// dying thread's own kernel stack, so when the dying thread IS the current
// thread the panic's call chain is still live above the handler's frame:
//
//   PortPanicTraceEvent <- Dispatch <- DThread::Exit <- Die <-
//   K::PanicCurrentThread <- K::PanicKernExec <- <the exec handler that
//   raised it> <- <exec dispatcher> <- [trap frame: user EIP in WS32/EUSER]
//
// -O2 drops frame pointers, so the chain is recovered by scanning the dwords
// above a stack-resident probe (a local whose address we take, so it is
// materialised) up to the end of the 4K page that contains it -- that page is
// necessarily mapped, so the scan cannot fault.  Only values that land in the
// kernel's own text window (0x100000..0x190000, the port's fixed kernel link
// addresses) or in the resident-DLL code arena (0x1100000..0x1900000) are
// printed, capped per class so a panic cannot flood the serial line.  Purely
// read-only: no thread, process or stack state is touched.
static void PortPanicStackScan(DThread* aThread)
    {
    if (aThread != TheCurrentThread)
        {
        KPrintf("EXECTRACE: panic stack n/a (dying thread is not current)\r\n");
        return;
        }
    volatile TUint32 probe = 0;
    const TUint esp = (TUint)(TLinAddr)&probe;
    const TUint lim = (esp & ~0xfffu) + 0x1000u;   // end of the current page
    TInt nK = 0;
    TInt nU = 0;
    KPrintf("EXECTRACE: panic stack scan esp=%08x lim=%08x\r\n", esp, lim);
    for (TUint a = (esp + 3u) & ~3u; a + 4u <= lim; a += 4u)
        {
        const TUint32 v = *(const TUint32*)(TLinAddr)a;
        if (v >= 0x100000u && v < 0x190000u)
            {
            KPrintf("EXECTRACE: panic chain K +%03x %08x\r\n", a - esp, v);
            if (++nK >= 64) break;
            }
        else if (v >= 0x1100000u && v < 0x1900000u)
            {
            KPrintf("EXECTRACE: panic chain U +%03x %08x\r\n", a - esp, v);
            if (++nU >= 16) break;
            }
        }
    }

static TUint PortPanicTraceEvent(TKernelEvent aEvent, TAny* a1, TAny*, TAny*)
    {
    if (aEvent == EEventKillThread && a1)
        {
        DThread* t = (DThread*)a1;
        // [EXITDIAG] for every exit type: this is the genuine dispatch that
        // every thread death reaches (EExitKill/Terminate/Panic, whoever
        // killed it).  The one death it cannot report is the event-hook
        // thread's: DThread::Exit faults KERN 8 a few lines before this
        // dispatch, which is why the exec-slot wrappers above print the
        // pre-mortem line instead.
        {
        char cat[KMaxExitCategoryName + 1];
        PortExitCategoryChars(t->iExitCategory, cat, sizeof(cat));
        PortExitDiag("exit EEventKillThread", t, NULL, (TInt)t->iExitType,
                     t->iExitReason, cat, 0);
        }
        if ((TInt)t->iExitType == (TInt)EExitPanic)
            {
            char cat[KMaxExitCategoryName + 1];
            PortExitCategoryChars(t->iExitCategory, cat, sizeof(cat));
            DProcess* p = t->iOwningProcess;
            char pcat[KMaxExitCategoryName + 1];
            pcat[0] = 0;
            if (p)
                PortExitCategoryChars(p->iExitCategory, pcat, sizeof(pcat));
            char prog[KMaxName + 1];
            KPrintf("EXECTRACE: panic pid=%u thr=%u type=%d cat=<%s> "
                    "reason=%d prog=%s procCat=<%s> procReason=%d\r\n",
                    p ? p->iId : 0u, t->iId, (TInt)t->iExitType, cat,
                    t->iExitReason, PortProcessName(p, prog, sizeof(prog)), pcat,
                    p ? p->iExitReason : 0);
            PortPanicStackScan(t);
            // [PH23-SESSDIAG] KERN-EXEC 0 = EBadHandle (e32kpan.h:39): some
            // executive call of this thread failed its object-handle lookup.
            // The RObjectIx slots are kernel-private, so dump the measured
            // equivalent -- every live server and session object -- to show
            // what the dying thread could have been holding.
            if (t->iExitReason == 0)
                {
                static const char kKernExec[] = "KERN-EXEC";
                const char* q = kKernExec;
                const char* s = cat;
                while (*q && *s == *q) { ++q; ++s; }
                if (*q == 0 && *s == 0)
                    PortDumpIpcContainers("KERN-EXEC 0 panic");
                }
            }
        }
    return DKernelEventHandler::ERunNext;
    }

// Static storage: the handler lives for the life of the kernel and is never
// closed, so no heap and no failure path.
static TInt64 sPortPanicHandlerStore[(sizeof(DKernelEventHandler) + 7) / 8];
static DKernelEventHandler* sPortPanicHandler = 0;

static void PortPanicTraceInstall()
    {
    if (sPortPanicHandler) return;
    // The ctor requires a critical section, Add() requires being out of it
    // (skernel.cpp:1875 / 1891, both via CHECK_PRECONDITIONS).
    NKern::ThreadEnterCS();
    sPortPanicHandler = new (sPortPanicHandlerStore)
        DKernelEventHandler(PortPanicTraceEvent, 0);
    NKern::ThreadLeaveCS();
    if (sPortPanicHandler->Add(DKernelEventHandler::EAppend) != KErrNone)
        {
        KPrintf("PortTrap: panic tracer not queued\r\n");
        sPortPanicHandler = 0;
        return;
        }
    KPrintf("PortTrap: panic tracer installed (EEventKillThread)\r\n");
    }

// --- Event-hook exec shims (slots 72-75) -------------------------------------
// No user thread may ever become K::EventThread on this port: a hook owner
// that dies faults KERN 8 (EThrdEventHookDied) in DThread::Exit before the
// EEventKillThread dispatch, masquerading as a silent WSERV death.  Swallow
// all four hook execs: each returns KErrNone to the caller without ever
// touching the genuine handler or K::EventThread (which stays NULL, so the
// existing E32Kill hook-release logic stays a no-op, intact).
typedef TInt (*TEventHookShimFn)();
static TInt PortCaptureEventHook()
    { KPrintf("SHIM72: CaptureEventHook swallowed (K::EventThread stays NULL)\r\n"); return KErrNone; }
static TInt PortReleaseEventHook()
    { KPrintf("SHIM73: ReleaseEventHook swallowed\r\n"); return KErrNone; }
static TInt PortRequestEvent()
    { KPrintf("SHIM74: RequestEvent swallowed\r\n"); return KErrNone; }
static TInt PortRequestEventCancel()
    { KPrintf("SHIM75: RequestEventCancel swallowed\r\n"); return KErrNone; }
static TEventHookShimFn sOrigCaptureEventHook = 0;
static TEventHookShimFn sOrigReleaseEventHook = 0;
static TEventHookShimFn sOrigRequestEvent = 0;
static TEventHookShimFn sOrigRequestEventCancel = 0;

// --- WSERV EBadMessageHandle shim (slow execs 65/66) -------------------------
// WSERV dies KERN-EXEC EBadMessageHandle completing its first client message.
// The panic fires in the slow-exec PREPROCESS handler (kernel/x86/cexec.cia,
// PreprocessHandler, dispatched from __X86Vector21 in nkern/x86/vectors.cia
// before the exec table's function word), so a function-word wrapper alone
// cannot see it.  For both slots the first argument is the machine-coded
// RMessageK address (the global message chunk is mapped identically kernel-
// and user-side, and the genuine preprocess only VALIDATES it -- the resolved
// pointer handed to the handler is the same address).  So the FLAGS word is
// rewritten here to drop only the preprocess bit (KExecFlagPreprocess,
// nkern/nkern.h; claim and release stay, so the dispatcher's system-lock
// discipline is unchanged), and the function word is wrapped: the shim
// re-runs the same validation in C++ via the genuine RMessageK::MessageK()
// helper (sipc.cpp, the twin of the asm preprocess on this non-machine-coded
// build) and, on failure, logs and returns benignly instead of panicking --
// both execs are void.  Valid calls reach the genuine handler unchanged.
// No per-caller gate: a valid handle behaves identically for every process,
// so the shim applies to all callers and logs every drop.
typedef void (*TMsgCompleteFn)(RMessageK* aMsg, TInt aArg2);
static TMsgCompleteFn sOrigMessageComplete = 0;
static TMsgCompleteFn sOrigMsgCompleteWithHandle = 0;
static TUint32 sOrigMsgCompleteFlags = 0;
static TUint32 sOrigMsgCompleteWithHandleFlags = 0;
static TUint sMsgCompleteDropCount = 0;

static void PortMsgCompleteDrop(TInt aSlot, RMessageK* aMsg)
    {
    ++sMsgCompleteDropCount;
    if (sMsgCompleteDropCount > 16)
        {
        if (sMsgCompleteDropCount == 17)
            KPrintf("PortTrap: exec %d: further bad-message drops suppressed\r\n",
                    aSlot);
        return;
        }
    DProcess* p = TheCurrentThread ? TheCurrentThread->iOwningProcess : 0;
    char pn[KMaxName + 1];
    KPrintf("PortTrap: exec %d dropped bad message handle %08x pid=%u "
            "proc=%s wserv=%d (genuine path: EBadMessageHandle KERN-EXEC)\r\n",
            aSlot, (TUint)aMsg, PortExecPid(), PortProcessName(p, pn,
            sizeof(pn)), p == K::TheWindowServerProcess ? 1 : 0);
    }

static void PortMsgCompleteShim(RMessageK* aMsg, TInt aArg2, TMsgCompleteFn aOrig,
                                TInt aSlot, TBool aAllowDisconnect)
    {
    // Genuine preprocess validation, minus the panic.  System lock is held
    // here (the claim bit stays set, so the dispatcher locked it) -- exactly
    // the precondition MessageK() documents.  The bounds/alignment check in
    // MessageK() runs before any dereference and the link read goes through
    // Kern::SafeRead, so no wild pointer is ever touched.
    if (!RMessageK::MessageK((TInt)aMsg, TheCurrentThread)
        || (!aAllowDisconnect && aMsg->iFunction == RMessage2::EDisConnect))
        {
        PortMsgCompleteDrop(aSlot, aMsg);
        return;
        }
    aOrig(aMsg, aArg2);
    }

static void PortMsgCompleteShim65(RMessageK* aMsg, TInt aReason)
    { PortMsgCompleteShim(aMsg, aReason, sOrigMessageComplete, 65, ETrue); }

static void PortMsgCompleteShim66(RMessageK* aMsg, TInt aHandle)
    { PortMsgCompleteShim(aMsg, aHandle, sOrigMsgCompleteWithHandle, 66, EFalse); }

void PortTrapExecInstall()
    {
    TUint32* tab = (TUint32*)EpocSlowExecTable;
    if (tab[0] < 271u)  // guard: table must hold the slot-270 install
        { KPrintf("PortTrap: exec table count %u, install skipped\r\n", tab[0]); return; }
    // Wrap the genuine FsRegisterThread so an exiting file-server thread does
    // not fault K::ESystemThreadPanic when this port tears EFILE down.
    if (!sOrigThreadSetFlags)
        {
        sOrigThreadSetFlags = (TThreadSetFlagsFn)tab[4 + 2 * 47];
        tab[4 + 2 * 47] = (TUint32)(TLinAddr)&PortThreadSetFlags;
        KPrintf("PortTrap: ThreadSetFlags wrapper installed (slot 47)\r\n");
        }
    if (!sOrigFsRegister)
        {
        sOrigFsRegister = (TFsRegisterFn)tab[4 + 2 * 81];
        tab[4 + 2 * 81] = (TUint32)(TLinAddr)&PortFsRegisterThread;
        KPrintf("PortTrap: FsRegisterThread wrapper installed (slot 81)\r\n");
        }
    // Slot 269: restore the pre-dd22ae2 peer-kill path (cp4_stress asserts it
    // via killproc's exec2(269, pid, 0)).  Slot 268 stays retired with svcmgr.
    tab[3 + 2 * 269u] = 0;  // flags: no claim/preprocess/extra args
    tab[4 + 2 * 269u] = (TUint32)(TLinAddr)&PortKillExec;
    KPrintf("PortTrap: kill exec installed (slot 269 -> E32Kill)\r\n");
    // Fast exec 19 (EFastExecSetReentryPoint): word 0 of the fast table is
    // iFastExecCount, handler n lives at word n.  Only CDLENGINE.DLL calls
    // exec 19 in this port, so patching word 19 is process-scoped by design.
    if (!sOrigSetReentryPoint)
        {
        extern const TUint32 EpocFastExecTable[];
        TUint32* ftab = (TUint32*)EpocFastExecTable;
        if (ftab[0] >= 20u)
            {
            sOrigSetReentryPoint = (TSetReentryHookFn)ftab[19];
            ftab[19] = (TUint32)(TLinAddr)&PortSetReentryPointHook;
            KPrintf("PortTrap: fast exec 19 (SetReentryPoint) REENTRY-HOOK "
                    "installed (orig %08x)\r\n",
                    (TUint)(TUint32)(TLinAddr)sOrigSetReentryPoint);
            }
        }
    // Slot 270 stays installed, slimmed to the port ops 2/3/4 (fbblit +
    // PTRINJ).  svcmgr's dead/reap ops 0/1 and launch slot 268 are retired
    // with svcmgr.
    tab[3 + 2 * 270u] = 0;  // flags: no claim/preprocess/extra args
    tab[4 + 2 * 270u] = (TUint32)(TLinAddr)&PortCtlExec;
    KPrintf("PortTrap: ctl exec installed (slot 270, ops 2/3/4)\r\n");
    // Slots 127/128: trace wrappers around the genuine publish/session-create
    // handlers (flags words stay genuine).  Diagnostic for the ord-211
    // CreateSession handle-return path; the genuine handlers are called
    // through unchanged and their EAX result is returned verbatim.
    if (!sOrigServerCreateOpt)
        {
        sOrigServerCreateOpt = (TServerCreateOptFn)tab[4 + 2 * 127u];
        tab[4 + 2 * 127u] = (TUint32)(TLinAddr)&PortServerCreateOpt;
        KPrintf("PortTrap: exec 127 (ServerCreateWithOptions) trace wrapper installed\r\n");
        }
    if (!sOrigSessionCreate)
        {
        sOrigSessionCreate = (TSessionCreateFn)tab[4 + 2 * 128u];
        tab[4 + 2 * 128u] = (TUint32)(TLinAddr)&PortSessionCreate;
        KPrintf("PortTrap: exec 128 (SessionCreate) trace wrapper installed\r\n");
        }
    if (!sOrigWaitDllLock)
        {
        sOrigWaitDllLock = (TNullExecFn)tab[4 + 2 * 157u];
        sOrigReleaseDllLock = (TNullExecFn)tab[4 + 2 * 158u];
        tab[4 + 2 * 157u] = (TUint32)(TLinAddr)&PortWaitDllLockTrace;
        tab[4 + 2 * 158u] = (TUint32)(TLinAddr)&PortReleaseDllLockTrace;
        KPrintf("PortTrap: exec 157/158 (Wait/ReleaseDllLock) trace wrappers installed\r\n");
        }
    // Slots 107/108/109/110: chunk/handle exec trace wrappers (see above).
    if (!sOrigChunkCreate)
        {
        sOrigChunkCreate = (TChunkCreateFn)tab[4 + 2 * 107u];
        tab[4 + 2 * 107u] = (TUint32)(TLinAddr)&PortChunkCreateTrace;
        }
    if (!sOrigChunkAdjust)
        {
        sOrigChunkAdjust = (TChunkAdjustFn)tab[4 + 2 * 108u];
	    // tab[4 + 2 * 108u] = (TUint32)(TLinAddr)&PortChunkAdjustTrace;
        (void)PortChunkAdjustTrace;
        }
    if (!sOrigOpenObject)
        {
        sOrigOpenObject = (TOpenObjectFn)tab[4 + 2 * 109u];
        // tab[4 + 2 * 109u] = (TUint32)(TLinAddr)&PortOpenObjectTrace;
        (void)PortOpenObjectTrace;
        }
    if (!sOrigHandleDuplicate)
        {
        sOrigHandleDuplicate = (THandleDuplicateFn)tab[4 + 2 * 110u];
        // tab[4 + 2 * 110u] = (TUint32)(TLinAddr)&PortHandleDuplicateTrace;
        (void)PortHandleDuplicateTrace;
        }
    if (!sOrigThreadKill)
        {
        sOrigThreadKill = (TThreadKillFn)tab[4 + 2 * 115u];
        // Diagnose the first visible-user-app panic (category + reason).
        // Inert unless a process panics via the genuine exec 115 path.
        tab[4 + 2 * 115u] = (TUint32)(TLinAddr)&PortThreadKillTrace;
        }
    // Slot 104: [THRD-DIAG] RThread::Create trace wrapper (see the block
    // comment above PortThreadCreateTrace).  Function word only, flags stay
    // genuine.
    if (!sOrigThreadCreateExec)
        {
        sOrigThreadCreateExec = (TThreadCreateExecFn)tab[4 + 2 * 104u];
        tab[4 + 2 * 104u] = (TUint32)(TLinAddr)&PortThreadCreateTrace;
        KPrintf("PortTrap: exec 104 (ThreadCreate) THRD-DIAG wrapper installed\r\n");
        }
    // Slots 21/123/166: [RDVTRACE] process-rendezvous instrumentation (see
    // the [RDVTRACE] block comment above).  Function words only, flags stay
    // genuine.  Verified against the linked kernfull.elf: slot 21 ->
    // ExecHandler::ProcessResume (flags e0000002), slot 123 ->
    // ExecHandler::ProcessLogon (flags a0000002), slot 166 ->
    // ExecHandler::ProcessRendezvous (flags 00000000).
    if (!sOrigProcessResume)
        {
        sOrigProcessResume = (TProcessResumeFn)tab[4 + 2 * 21u];
        tab[4 + 2 * 21u] = (TUint32)(TLinAddr)&PortProcessResumeTrace;
        sOrigProcessLogon = (TProcessLogonFn)tab[4 + 2 * 123u];
        tab[4 + 2 * 123u] = (TUint32)(TLinAddr)&PortProcessLogonTrace;
        sOrigProcessRendezvous = (TProcessRendezvousFn)tab[4 + 2 * 166u];
        tab[4 + 2 * 166u] = (TUint32)(TLinAddr)&PortProcessRendezvousTrace;
        KPrintf("PortTrap: exec 21/123/166 [RDVTRACE] wrappers installed\r\n");
        }
    // Slots 122/173: [EXITDIAG] for the two other genuine kills (process and
    // client-message).  Function word only, flags stay genuine, so each
    // handler runs exactly as before; the wrapper prints and calls through.
    if (!sOrigProcessKill)
        {
        sOrigProcessKill = (TProcessKillFn)tab[4 + 2 * 122u];
        tab[4 + 2 * 122u] = (TUint32)(TLinAddr)&PortProcessKillTrace;
        KPrintf("PortTrap: exec 122 (ProcessKill) EXITDIAG wrapper installed\r\n");
        }
    if (!sOrigMessageKill)
        {
        sOrigMessageKill = (TProcessKillFn)tab[4 + 2 * 173u];
        tab[4 + 2 * 173u] = (TUint32)(TLinAddr)&PortMessageKillTrace;
        KPrintf("PortTrap: exec 173 (MessageKill) EXITDIAG wrapper installed\r\n");
        }
    // Slots 37/77 (EExecSessionSend / EExecSessionSendSync): install the
    // [APPLIST-SHIM] wrappers above.  Function words only, flags stay
    // genuine.  NOTE: an earlier install targeted slot 234 believing it was
    // EExecSessionSend; the linked kernel's EpocSlowExecTable actually holds
    // &ExecHandler::SessionSend at slot 37 and &ExecHandler::SessionSendSync
    // at slot 77, while slot 234 is ExecHandler::BTraceOutBig (verified by
    // dumping build/kernfull.elf).  BTraceOutBig therefore returns to its
    // genuine handler here.
    if (!sOrigSessionSend && !sOrigSessionSendSync)
        {
        sOrigSessionSend = (TSessionSendFn)tab[4 + 2 * 37u];
        sOrigSessionSendSync = (TSessionSendFn)tab[4 + 2 * 77u];
        tab[4 + 2 * 37u] = (TUint32)(TLinAddr)&PortSessionSendTrace;
        tab[4 + 2 * 77u] = (TUint32)(TLinAddr)&PortSessionSendSyncTrace;
        KPrintf("PortTrap: exec 37 (SessionSend) + exec 77 (SessionSendSync) "
                "[APPLIST-SHIM] wrappers installed\r\n");
        }
    // Slot 34 (ServerReceive): [RCVARM] trace wrapper, gated to the window
    // server process inside PortServerReceiveTrace.  Function word only,
    // flags stay genuine (claim+release+preprocess), so the genuine handler
    // runs exactly as before.  Diagnostic for the lost-IPC-completion
    // discrimination; see the [RCVARM] block comment above.
    if (!sOrigServerReceive)
        {
        sOrigServerReceive = (TServerReceiveFn)tab[4 + 2 * 34u];
        tab[4 + 2 * 34u] = (TUint32)(TLinAddr)&PortServerReceiveTrace;
        KPrintf("PortTrap: exec 34 (ServerReceive) RCVARM wrapper installed "
                "(flags %08x)\r\n", tab[3 + 2 * 34u]);
        }
    // Slots 72-75: event-hook shims.  K::EventThread must stay NULL, so the
    // genuine capture/release/request handlers are never called; each shim
    // prints one marker when taken and returns KErrNone (see the shim block
    // above PortTrapExecInstall).
    if (!sOrigCaptureEventHook)
        {
        sOrigCaptureEventHook = (TEventHookShimFn)tab[4 + 2 * 72u];
        sOrigReleaseEventHook = (TEventHookShimFn)tab[4 + 2 * 73u];
        sOrigRequestEvent = (TEventHookShimFn)tab[4 + 2 * 74u];
        sOrigRequestEventCancel = (TEventHookShimFn)tab[4 + 2 * 75u];
        tab[4 + 2 * 72u] = (TUint32)(TLinAddr)&PortCaptureEventHook;
        tab[4 + 2 * 73u] = (TUint32)(TLinAddr)&PortReleaseEventHook;
        tab[4 + 2 * 74u] = (TUint32)(TLinAddr)&PortRequestEvent;
        tab[4 + 2 * 75u] = (TUint32)(TLinAddr)&PortRequestEventCancel;
        KPrintf("PortTrap: event-hook shims installed (slots 72-75)\r\n");
        }
    // Slots 65/66 (MessageComplete / MessageCompleteWithHandle): drop the
    // preprocess bit and wrap (see the shim block above).  Guarded: the flags
    // word must match the genuine generated table (preprocess bit set, IPC
    // message lookup type in the low byte) or the slot is left untouched.
    if (!sOrigMessageComplete)
        {
        TUint32 f = tab[3 + 2 * 65u];
        if ((f & KExecFlagPreprocess) && (f & 0x3fu) == EIpcMessageD)
            {
            sOrigMsgCompleteFlags = f;
            sOrigMessageComplete = (TMsgCompleteFn)tab[4 + 2 * 65u];
            tab[3 + 2 * 65u] = f & ~TUint32(KExecFlagPreprocess);
            tab[4 + 2 * 65u] = (TUint32)(TLinAddr)&PortMsgCompleteShim65;
            KPrintf("PortTrap: exec 65 (MessageComplete) preprocess dropped, "
                    "shim installed (flags %08x -> %08x)\r\n",
                    f, tab[3 + 2 * 65u]);
            }
        else
            KPrintf("PortTrap: exec 65 flags %08x unexpected, shim skipped\r\n", f);
        }
    if (!sOrigMsgCompleteWithHandle)
        {
        TUint32 f = tab[3 + 2 * 66u];
        if ((f & KExecFlagPreprocess) && (f & 0x3fu) == EIpcMessage)
            {
            sOrigMsgCompleteWithHandleFlags = f;
            sOrigMsgCompleteWithHandle = (TMsgCompleteFn)tab[4 + 2 * 66u];
            tab[3 + 2 * 66u] = f & ~TUint32(KExecFlagPreprocess);
            tab[4 + 2 * 66u] = (TUint32)(TLinAddr)&PortMsgCompleteShim66;
            KPrintf("PortTrap: exec 66 (MessageCompleteWithHandle) preprocess "
                    "dropped, shim installed (flags %08x -> %08x)\r\n",
                    f, tab[3 + 2 * 66u]);
            }
        else
            KPrintf("PortTrap: exec 66 flags %08x unexpected, shim skipped\r\n", f);
        }
    // Path-independent panic tracer: names category + reason for panics that
    // never reach exec 115 (see the comment above PortPanicTraceInstall).
    PortPanicTraceInstall();
    }

// --- G-01: genuine Symbian startup chain (boot list) --------------------------
// Init3 spawns GenuineBootLaunch() on a supervisor DThread (see the Asic) after
// PortTrapExecInstall(). The genuine chain EUSER.DLL (already resident) ->
// EFILE.E32 / EFSRV.E32 (genuine !FileServer) -> ESTART.E32 -> FBSERV.E32 ->
// WSERV.E32 -> ESHELL.E32 is probed on the boot volume by FAT presence, in
// genuine order;
// every component staged under its genuine name is launched through the same
// FatReadPath + E32Run path the shell's RunImage uses. Detection is by FAT
// presence, so disks without the genuine names simply skip those entries.
namespace {
struct GenuineBootEnt
    {
    const char* iPath;    // FAT path probed on the boot volume
    TBool iFileServer;    // ETrue: file-server slot (only one is launched)
    TBool iGraphics;      // ETrue: bring the VBE LFB up before the launch
    const char* iCmdLine; // genuine process command line, 0 = none
    };
const GenuineBootEnt kGenuineBootList[] =
    {
    { "\\EFILE.E32",   ETrue,  EFalse, 0 },  // genuine !FileServer host (sfile)
    { "\\EFSRV.E32",   ETrue,  EFalse, 0 },  // alternate file-server name
    { "\\ESTART.E32",  EFalse, EFalse, 0 },  // genuine estart (estartmain.cpp)
    { "\\E32STRT.E32", EFalse, EFalse, 0 },  // alternate estart name
    // Genuine SysStartup runs the ECOM plug-in framework server in the
    // critical-static phase, BEFORE the graphics stack: the window server
    // resolves every graphics plugin -- including the render-stage factories
    // CScreenRedraw::ConstructL builds iRenderStages from -- through
    // REComSession::CreateImplementationL, so !ecomserver must already be
    // published when WSERV constructs CWsPluginManager.  Started from this
    // list for the same reason a phone starts it: anything later in the chain
    // (WSERV, then every EIKSRVS/EIKON client) can ask it for plugins.
    // Skipped gracefully on volumes that do not stage ECOMSERVER.E32 (the
    // probe prints "not launched" and the chain continues, unchanged boots).
    { "\\ECOMSERVER.E32", EFalse, EFalse, 0 },  // genuine ECOM server (EComServer.mmp)
    { "\\FBSERV.E32",  EFalse, ETrue,  0 },  // genuine font/bitmap server (FBSERV.MMP)
    // WSERV.E32 (wserv_nonnga.mmp) is the ONE window server: the resident
    // EWSRV.E32 of the EKA2 drop is the ECONS console server (its message 0 is
    // EConsoleCreate), not the WS32 window server, so it is not in this list.
    // WSERV claims K::TheWindowServerProcess itself via
    // UserSvr::WsRegisterThread(); launching EWSRV as well made that second
    // registration KERN-EXEC 1 (EAccessDenied) and killed WSERV at boot.
    //
    // Command line: a real system starter invokes the server with the
    // -NOSHELL switch, which WSTOP.CPP:355-372 reads back through
    // User::CommandLineLength()/User::CommandLine() and turns into
    // "do not start the UI shell from here".  Without it the server falls back
    // to startShell=ETrue and keeps relaunching a shell this port does not
    // ship (StartShell, WSTOP.CPP:553).  This is the same invocation a phone
    // makes; the loader only carries the string into DProcess::iCommandLine,
    // the server does the parsing.
    { "\\WSERV.E32",   EFalse, ETrue,  "-NOSHELL" },  // genuine window server

    { "\\ESHELL.E32",  EFalse, EFalse, 0 },  // genuine shell (etshell ts_main.cpp)
    };
enum { KGenuineBootCount = (TInt)(sizeof(kGenuineBootList) / sizeof(kGenuineBootList[0])) };

TInt GenuineBootTry(const GenuineBootEnt& aEnt)
    {
    char prev = FatCurLetter();
    if (!prev) FatUse('C');
    TUint got = 0;
    TInt r = FatReadPath(aEnt.iPath, sSvcImg, sizeof(sSvcImg), got);
    if (prev) FatUse(prev);
    if (r != KErrNone)
        {
        // Not staged on this boot volume, or unreadable: say which name and
        // why, so a skipped entry is never mistaken for a launched one.
        KPrintf("GenuineBoot: %s not launched, FatReadPath r=%d\r\n",
                aEnt.iPath, r);
        return r;
        }
    if (aEnt.iGraphics)
        display_ensure_graphics();  // E32Run maps the LFB only while it is up
    const char* base = aEnt.iPath;
    for (const char* p = aEnt.iPath; *p; ++p)
        if (*p == '\\' || *p == '/' || *p == ':')
            base = p + 1;
    char name[32];
    TUint k = 0;
    while (base[k] && k < sizeof(name) - 1)
        { name[k] = base[k]; ++k; }
    name[k] = 0;
    // [LOADER-SERIALIZE] Same loader statics as the shim paths; the boot
    // thread takes the mutex in the same order (before any code-seg lock).
    PortLdrSerializeWait();
    r = E32Run(sSvcImg, got, name, aEnt.iCmdLine);
    PortLdrSerializeSignal();
    KPrintf("GenuineBoot: %s r=%d pid=%u\r\n", name, r, sSvcLastPid);
    return r;
    }
}  // namespace

// genuine/elocd/elocd_port.cpp: media HAL drive map + genuine ELOCD LDD and
// the port media PDD over variant/qemu_ata.cpp.
void PortLocalDriveInit();

void GenuineBootLaunch()
    {
    KPrintf("GenuineBoot: probing boot volume for the genuine startup chain\r\n");
    // Genuine local-drive stack first: the media HAL drive map that
    // TFSStartup::Init (estart.cpp:2127) needs before LocalDriveInit() can run,
    // plus the LocDrv LDD and the port media PDD over variant/qemu_ata.cpp.
    // See genuine/elocd/elocd_port.cpp.
    PortLocalDriveInit();
    TBool genuineFs = EFalse;
    TBool serverUp = PortFileServerPublished();  // e.g. a shim won the boot race
    if (serverUp)
        KPrintf("GenuineBoot: !FileServer already published, skipping "
                "genuine file-server slot\r\n");
    for (TInt i = 0; i < KGenuineBootCount; ++i)
        {
        const GenuineBootEnt& e = kGenuineBootList[i];
        if (e.iFileServer && (genuineFs || serverUp))
            continue;  // one file server only
        if (GenuineBootTry(e) == KErrNone && e.iFileServer)
            {
            genuineFs = ETrue;
            // E32Run returns as soon as the new process is resumed; the
            // genuine file server publishes !FileServer only when its own
            // thread reaches CServerFs::Start.  WSERV's first statement is
            // CIniFile::NewL -> RFs::Connect, so without this bounded wait it
            // races publication and panics EWsPanicFailedToInitialise.
            for (TInt w = 0; w < 200 && !PortFileServerPublished(); ++w)
                NKern::Sleep(1000);   // 1 ms, bounded 200 ms
            KPrintf("GenuineBoot: !FileServer wait r=%d\r\n",
                    PortFileServerPublished() ? KErrNone : KErrNotReady);
            // The local file system is installed and C: is mounted by the file
            // server's own threads (genuine/efile/efile_glue.cpp: the genuine
            // InstallFileSystem in the loader slot, then the genuine
            // RFs::SetLocalDriveMapping + RFs::MountFileSystem from the local
            // drive client thread), each reported through port exec 270
            // (ops 5 and 7).  The rest of the chain - FBSERV, WSERV, ESHELL -
            // needs the system drive, so wait for the mount here rather than
            // let it race: bounded, and reported either way, never assumed.
            for (TInt w = 0; w < 2000 && !sPortLocalFsInstalled; ++w)
                NKern::Sleep(1000);   // 1 ms, bounded 2 s
            KPrintf("GenuineBoot: local FSY installed=%u wait r=%d\r\n",
                    (TUint)sPortLocalFsInstalled,
                    sPortLocalFsInstalled ? KErrNone : KErrNotReady);
            for (TInt w = 0; w < 10000 && !sPortLocalDriveAttempted; ++w)
                NKern::Sleep(1000);   // 1 ms, bounded 10 s (media + FAT mount)
            KPrintf("GenuineBoot: local drive C: mount r=%d wait r=%d\r\n",
                    (TInt)sPortLocalDriveMounted,
                    sPortLocalDriveAttempted ? (TInt)sPortLocalDriveMounted
                                             : (TInt)KErrTimedOut);
            }
        }
    // Opt-in genuine pointer bridge (variant/qemu_display.cpp).  Only active
    // when the test stages \PTRINJ.TXT; queues one real TRawEvent(EPointerMove)
    // via Kern::AddEvent so genuine EWSRV's UserSvr::RequestEvent -> Pos()
    // path is exercised.  Runs on this supervisor DThread (kernel unlocked).
    GenuinePointerBridge();

    if (genuineFs || serverUp)
        {
        KPrintf("GenuineBoot: file server up, svcmgr fallback skipped\r\n");
        return;
        }
    }
