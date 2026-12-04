"""Slot mutual exclusion (design §2.1).

One file, one protocol: flock on .sybian/qemu-slot.lock. The lock file's
content is never read or written; the human-readable record lives in
.sybian/runs/.holder.json, is written only while the flock is held, and is
DESCRIPTIVE ONLY — possibly stale, never consulted for correctness. flock is
released by the kernel on process death (including SIGKILL), so there is no
stale-lock takeover code (design §7.2).
"""
import fcntl
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PORT = Path(__file__).resolve().parents[2]
RETRY_S = 0.5   # flock retry cadence (hand-off latency after a release)
POLL_S = 10     # holder-message cadence while waiting


class SlotBusy(Exception):
    """The slot flock stayed busy past the wait budget."""

    def __init__(self, holder, elapsed):
        super().__init__(f"slot busy for {int(elapsed)}s")
        self.holder = holder
        self.elapsed = elapsed


def lock_path():
    """SYBIAN_SLOT_LOCK overrides the lock file — testing the wrapper without
    contending for the live slot. Never set it for real boots."""
    return Path(os.environ.get("SYBIAN_SLOT_LOCK")
                or (PORT / ".sybian" / "qemu-slot.lock"))


def holder_path():
    return PORT / ".sybian" / "runs" / ".holder.json"


def read_holder():
    try:
        return json.loads(holder_path().read_text())
    except (OSError, ValueError):
        return {}


def _starttime(pid):
    try:
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError, ValueError):
        return None


def _write_holder(agent, card, run_id, harness):
    p = holder_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    rec = {"agent": agent, "card": card, "run_id": run_id,
           "pid": os.getpid(), "proc_starttime": _starttime(os.getpid()),
           "harness": harness,
           "acquired_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "note": "descriptive only; the flock is the lock"}
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(rec, indent=1) + "\n")
    tmp.replace(p)


def ancestor_holds():
    """SYBIAN_SLOT_HELD=1 in our environment: a wrapper ancestor already
    holds the slot; taking the lock again would self-deadlock (design §2.1.4).
    """
    return os.environ.get("SYBIAN_SLOT_HELD") == "1"


def self_locks(cmd):
    """Pre-classification (design §2.1.4): if the command's own source takes
    the slot flock itself, the wrapper must not lock — the child owns it.
    Wrong in exactly one direction (a dynamically locking child), which is
    why SYBIAN_SLOT_HELD is the step-2 endgame and this grep the bootstrap.
    """
    for arg in cmd[:6]:
        try:
            p = Path(arg)
            if not p.is_file() or p.stat().st_size > (2 << 20):
                continue
            text = p.read_bytes().decode("utf-8", "replace")
            if "qemu-slot.lock" in text and "flock" in text:
                return True
        except OSError:
            continue
    return False


def acquire(agent, card, run_id, harness, timeout_s=900.0):
    """flock LOCK_EX with a bracketed, named wait (design §2.1.2). The flock
    is retried every RETRY_S so hand-off latency after a release stays
    sub-second; the holder line is printed every POLL_S. Raises SlotBusy
    past the budget; OSError on infrastructure failure (fail-open is the
    caller's job)."""
    lp = lock_path()
    lp.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lp, os.O_CREAT | os.O_RDWR, 0o644)
    t0, last_msg = time.monotonic(), None
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            elapsed = time.monotonic() - t0
            if elapsed >= timeout_s:
                os.close(fd)
                raise SlotBusy(read_holder(), elapsed)
            if last_msg is None or elapsed - last_msg >= POLL_S:
                last_msg = elapsed
                h = read_holder()
                print(f"syb: waiting on slot ({int(elapsed)}s/"
                      f"{int(timeout_s)}s, holder={h.get('agent', '?')} "
                      f"card={h.get('card', '?')} run={h.get('run_id', '?')})",
                      file=sys.stderr, flush=True)
            time.sleep(min(RETRY_S, max(0.05, timeout_s - elapsed)))
    _write_holder(agent, card, run_id, harness)
    return fd


def release(fd):
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)
    try:
        holder_path().unlink()
    except OSError:
        pass  # stale holder metadata is documented as harmless


def foreign_qemu():
    """Pre-boot probe (design §2.1.5): any qemu-system-i386 owned by a
    process outside our own ancestry means the slot is in use by a
    non-cooperating boot. Returns [(pid, cwd, cmdline), ...]."""
    ancestors, p = set(), os.getpid()
    while p > 1:
        ancestors.add(p)
        try:
            with open(f"/proc/{p}/stat") as fh:
                p = int(fh.read().rsplit(")", 1)[1].split()[1])
        except (OSError, IndexError, ValueError):
            break
    found = []
    try:
        entries = list(os.scandir("/proc"))
    except OSError:
        return found
    for e in entries:
        if not e.name.isdigit() or int(e.name) in ancestors:
            continue
        try:
            with open(f"/proc/{e.name}/cmdline", "rb") as fh:
                cmd = fh.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
        except OSError:
            continue
        if "qemu-system-i386" in cmd:
            try:
                cwd = os.readlink(f"/proc/{e.name}/cwd")
            except OSError:
                cwd = "?"
            found.append((int(e.name), cwd, cmd[:160]))
    return found
