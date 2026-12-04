#!/usr/bin/env python3
"""r1_tss_esp0_test.py -- READ-ONLY static check of the layout-neutral
long-provider-key mechanism in variant/e32load.cpp.

The file name is historical.  It used to verify a four-point TSS/ESP0 theory of
the "first ring-3 entry faults" symptom; checks (1)-(3) of that theory have been
RETIRED because the theory is falsified (see RETIRED below).  Only the
source-level long-key/layout invariant is still checked.  Nothing is built,
executed or edited: the tool reads source text only.

Retained check:
  (1) Over-long provider keys are handled layout-neutrally in e32load.cpp: a
      fixed-size alias (mark byte + hash hex) in the 16-byte key field backed
      by a long-key side table, so KE32DllKeyLen stays 16 and no struct size
      or static address changes.

RETIRED (falsified, kept here only as a record of what was believed):
  (-) "qemu_tss ESP0 is published from the launching thread's stack top before
      proc->Resume()" -- moot.  The shipped kernel's resched_do_thread_switch
      (kernfull.elf 0x12bde8 / genuine nkern/x86/ncsched.cia:175-179) writes
      TSS.ESP0 = iStackBase+iStackSize on EVERY thread switch, so no thread can
      run on a stale ESP0.  There is nothing for the port to publish.
  (-) "X86_TSS_Ptr is re-published to qemu_tss on address-space switch" -- the
      same kernel path already writes into the live TSS that X86_TSS_Ptr
      names; a per-switch republish in PdProcessSwitch would be redundant.
  (-) "the shared sTssStack scratch stack for resident process entry is gone"
      -- the stack top it supplies is exactly what the kernel re-writes per
      switch, so its presence is not evidence of anything.
  The actual symptom is a #UD from a real user-mode branch to a raw
  code-section offset (CENTRALREPOSITORYSRV EIP=0x0f, FBSERV EIP=0x293) with an
  untouched user ESP3 -- see docs/S60_LAUNCH_BLOCKERS.md section 14.  A
  diagnostic hook now reports that shape: qemu-port/mmu/pd.cpp (TheExcVectors[6])
  and the ENTRY-CHK / iExp[] logging in variant/e32load.cpp.

Each check prints PASS/FAIL with exact file:line evidence.  Exit status is
nonzero if the check fails: a failing run means the mechanism is not in the
tree, which is a factual result, not a tool error.

Usage: python3 r1_tss_esp0_test.py [--root REPO_ROOT] [--quiet-evidence]
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.dirname(os.path.dirname(HERE))  # qemu-port/tools -> repo root

RETIRED = (
    ("qemu_tss ESP0 published from the launching thread stack top "
     "(iStackBase + iStackSize) before proc->Resume()",
     "moot: the genuine resched_do_thread_switch writes TSS.ESP0 on every "
     "thread switch (nkern/x86/ncsched.cia:175-179)"),
    ("X86_TSS_Ptr re-published to qemu_tss on address-space switch (pd.cpp)",
     "redundant: the same kernel path writes the live TSS X86_TSS_Ptr names"),
    ("shared sTssStack scratch stack for resident process entry removed",
     "irrelevant: its stack top is re-written per switch by the kernel, so it "
     "is not evidence of a stale ESP0"),
)


# --- source helpers --------------------------------------------------------

def strip_code(line):
    """Drop string/char literals and // comments so brace and token scanning
    is not confused by asm() payloads."""
    out = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == "/" and i + 1 < n and line[i + 1] == "/":
            break
        if c in "\"'":
            q = c
            i += 1
            while i < n:
                if line[i] == "\\":
                    i += 2
                    continue
                if line[i] == q:
                    i += 1
                    break
                i += 1
            out.append(" ")
            continue
        out.append(c)
        i += 1
    return "".join(out)


class Src:
    def __init__(self, root, relpath):
        self.relpath = relpath
        self.path = os.path.join(root, relpath)
        self.exists = os.path.isfile(self.path)
        self.lines = []
        if self.exists:
            with open(self.path, "r", errors="replace") as f:
                self.lines = f.read().splitlines()
        self.code = [strip_code(l) for l in self.lines]

    def ev(self, lineno):
        """Exact `path:line  text` evidence for a 1-based line number."""
        if not (1 <= lineno <= len(self.lines)):
            return "%s:%d  <out of range>" % (self.relpath, lineno)
        return "%s:%d  %s" % (self.relpath, lineno, self.lines[lineno - 1].strip())

    def is_comment_only(self, lineno):
        s = self.lines[lineno - 1].strip()
        return s.startswith("//") or s.startswith("*") or s.startswith("/*")

    def find(self, pattern):
        rx = re.compile(pattern)
        return [i + 1 for i, c in enumerate(self.code) if rx.search(c)]


def read_header_enum(root, relpath, name):
    s = Src(root, relpath)
    if not s.exists:
        return None, s
    rx = re.compile(r"\b" + re.escape(name) + r"\s*=\s*(-?(?:0[xX][0-9a-fA-F]+|\d+))")
    for i, c in enumerate(s.code):
        m = rx.search(c)
        if m:
            return (int(m.group(1), 0), i + 1), s
    return None, s


# --- check ----------------------------------------------------------------

def check_long_key_alias(root, e32):
    """Over-long keys are interned beside a fixed-size alias in the 16-byte key.

    Layout-neutral mechanism: KE32DllKeyLen stays 16, the fixed key field keeps
    a fixed-size alias (mark byte + FNV-1a hex), and the real name lives in a
    side table after sResidents.  Widening the key field instead would move
    every static after it, so this check asserts the key field did NOT grow.
    """
    rel = "qemu-port/variant/qemu_variant.h"
    got, hdr = read_header_enum(root, rel, "KE32DllKeyLen")
    ev = []
    ok = True

    # (a) the shared constant is still 16 bytes
    if got is None:
        if not hdr.exists:
            return False, ["missing file %s" % rel]
        return False, ["%s: KE32DllKeyLen definition not found" % rel]
    key_len, ln = got
    ev.append(hdr.ev(ln))
    if key_len != 16:
        ok = False
        ev.append("        -> expected 16 (struct layout unchanged), "
                  "found %d: the key field was widened" % key_len)

    # (b) side table + alias helper + alias tag
    need = [
        ("long-key side table",
         r"\b\w*LongKeys?\w*\s*\[[^\]]*\]\s*;"),
        ("long-key alias helper",
         r"\bstatic\s+(?:const\s+)?char\s*\*\s*\w*LongKey\w*Name\s*\("),
        ("alias tag constant",
         r"\b\w*Alias\w*Mark\w*\s*=\s*0?[xX]?[0-9a-fA-F]+"),
    ]
    for what, pattern in need:
        hits = [h for h in e32.find(pattern) if not e32.is_comment_only(h)]
        if hits:
            ev.append(e32.ev(hits[0]))
        else:
            ok = False
            ev.append("%s: no %s found (pattern %s)"
                      % (e32.relpath, what, pattern))

    # (c) the alias is fixed-size: sized by KE32DllKeyLen, as is the key field
    fixed = [
        ("alias storage", r"\b\w+\s+(\w*[Aa]lias\w*)\s*\[\s*KE32DllKeyLen\s*\]"),
        ("key field", r"\biKey\s*\[\s*KE32DllKeyLen\s*\]"),
    ]
    for what, pattern in fixed:
        hits = [h for h in e32.find(pattern) if not e32.is_comment_only(h)]
        if hits:
            ev.append(e32.ev(hits[0]))
        else:
            ok = False
            ev.append("%s: %s is not sized by KE32DllKeyLen (pattern %s)"
                      % (e32.relpath, what, pattern))

    if ok:
        ev.append("        -> alias lives inside the 16-byte key field; "
                  "struct size and static layout unchanged")
    return ok, ev


# --- main -----------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(
        description="read-only long-key/layout verifier (TSS/ESP0 checks retired)")
    ap.add_argument("--root", default=DEFAULT_ROOT, help="repo root (default: %(default)s)")
    ap.add_argument("--quiet-evidence", action="store_true", help="omit evidence lines")
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    e32 = Src(root, "qemu-port/variant/e32load.cpp")
    if not e32.exists:
        print("cannot verify: missing %s (root=%s)" % (e32.relpath, root))
        return 2

    checks = [
        ("over-long provider keys interned beside a fixed-size alias in the "
         "16-byte key field (KE32DllKeyLen stays 16, layout unchanged)",
         check_long_key_alias(root, e32)),
    ]

    print("r1 long-key layout check -- root=%s" % root)
    print("TSS/ESP0 checks (1)-(3) RETIRED: the theory is falsified -- the genuine")
    print("resched_do_thread_switch writes TSS.ESP0 on every thread switch, so no")
    print("stale ESP0 is possible; the real symptom is a ring-3 #UD from a raw")
    print("code-section offset (see RETIRED in this file's docstring).")
    print("")
    fails = 0
    for idx, (title, (ok, ev)) in enumerate(checks, 1):
        print("[ %s ] (%d) %s" % ("PASS" if ok else "FAIL", idx, title))
        if not args.quiet_evidence:
            for line in ev:
                print("         " + line)
        if not ok:
            fails += 1
        print("")

    total = len(checks)
    print("RESULT: %s  (%d/%d pass, %d fail)" %
          ("PASS" if fails == 0 else "FAIL", total - fails, total, fails))
    if fails:
        print("Note: a FAIL here means the mechanism is not in the tree; "
              "this tool reports the tree as-is and does not modify it.")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
