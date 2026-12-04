#!/usr/bin/env python3
"""probe_pro.py -- derive the genuine CACLIENT source set from the qmake
.pro/.pri files.

caclient is qmake-built (no MMP).  The genuine source set is therefore the
SOURCES/HEADERS/INCLUDEPATH/DEFINES/LIBS lists in contentstorage/caclient/
caclient.pro and the .pri files it includes (caclient.pri, then
caclient_s60.pri inside the symbian: scope; the !symbian stub .pri is
skipped) -- NOT an invented list.  The parser walks the real files
(read-only) with a small qmake-scope state machine:

  * ``symbian: { ... }`` scopes are KEPT (the EABI .def we bind is the
    Symbian one); ``!symbian: { ... }`` (Win32) scopes are skipped.
  * ``include(x.pri)`` is followed relative to the including file's
    directory, recursively.
  * ``+=``, ``*=``, ``=``, ``-=`` assignments are accumulated for
    SOURCES/HEADERS/INCLUDEPATH/DEFINES/LIBS and TARGET.UID3; backslash
    continuations are joined; ``./src/*.cpp`` globs are expanded against
    the including file's directory.
  * Unknown constructs (functions, scopes we do not model) are ignored for
    the source set -- never used to invent extra sources.

Output: obj/probe.json (generated, never committed).
Usage: python3 genuine/caclient/probe_pro.py [--print]
"""
import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OBJ = HERE / "obj"
UPHS = HERE.parents[2] / "upstream-symbian" / "oss.FCL.sf.mw.homescreensrv"
PRO = UPHS / "contentstorage" / "caclient" / "caclient.pro"

TRACKED = ("SOURCES", "HEADERS", "INCLUDEPATH", "DEFINES", "LIBS")
ASSIGN = re.compile(r"^([A-Za-z0-9_.]+)\s*(\+=|\*=|-=|=)\s*(.*)$")
INCLUDE = re.compile(r"^\s*include\s*\(\s*([^)]+?)\s*\)\s*$")

_SCOPE_TRUE = {"symbian", "unix", "release"}
_SCOPE_FALSE = {"!symbian", "win32", "mac", "debug", "testcase"}


def logical_lines(path):
    """Yield (lineno, text) with qmake '\\' continuations joined."""
    pending, start = "", 0
    for n, raw in enumerate(path.read_text(errors="replace").splitlines(), 1):
        line = raw.split("#", 1)[0].rstrip()
        if not start:
            start = n
        if line.endswith("\\"):
            pending += line[:-1] + " "
            continue
        yield start, pending + line
        pending, start = "", 0
    if pending:
        yield start, pending


def expand_globs(tokens, base):
    out = []
    for tok in tokens:
        tok = tok.strip()
        if not tok or tok.startswith("$$"):
            continue
        if any(c in tok for c in "*?"):
            for hit in sorted(base.glob(tok.removeprefix("./"))):
                if hit.is_file():
                    out.append(str(hit.resolve()))
        else:
            out.append(str((base / tok).resolve()))
    return out


def parse_stmt(code, acc, stack, base):
    if not all(stack):
        return
    m = ASSIGN.match(code)
    if not m:
        return
    key, op, val = m.group(1), m.group(2), m.group(3).strip()
    if key == "TARGET.UID3":
        if re.match(r"^0x[0-9A-Fa-f]+$", val):
            acc["uid3"] = int(val, 16)
        return
    if key not in TRACKED:
        return
    tokens = [t for t in val.replace("\\", " ").split() if t]
    if key in ("SOURCES", "HEADERS"):
        tokens = expand_globs(tokens, base)
    if key == "INCLUDEPATH":
        tokens = [str((base / t).resolve()) for t in tokens]
    if op == "=":
        acc[key] = list(tokens)
    elif op == "-=":
        acc[key] = [t for t in acc.get(key, []) if t not in tokens]
    else:
        acc.setdefault(key, [])
        for t in tokens:
            if key == "INCLUDEPATH" and t in acc[key]:
                continue
            acc[key].append(t)


def parse_pro(path, acc, stack, seen):
    path = Path(path).resolve()
    if path in seen:
        return
    seen.add(path)
    base = path.parent
    for lineno, line in logical_lines(path):
        code = line.strip()
        if not code:
            continue
        m = INCLUDE.match(code)
        if m:
            inc = base / m.group(1)
            if inc.exists():
                parse_pro(inc, acc, stack, seen)
            continue
        sm = re.match(r"^(!?[\w.]+)\s*:\s*\{\s*(.*)$", code)
        if sm:
            stack.append(sm.group(1) in _SCOPE_TRUE)
            rest = sm.group(2)
            if rest:
                for stmt in rest.split(";"):
                    parse_stmt(stmt, acc, stack, base)
            continue
        if code == "}" or code.startswith("} else"):
            if stack:
                stack.pop()
            continue
        cm = re.match(r"^(!?[\w.]+)\s*:\s*(.+)$", code)
        if cm and cm.group(1) in _SCOPE_TRUE | _SCOPE_FALSE:
            stack.append(cm.group(1) in _SCOPE_TRUE)
            parse_stmt(cm.group(2), acc, stack, base)
            stack.pop()
            continue
        parse_stmt(code, acc, stack, base)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print", dest="pr", action="store_true")
    args = ap.parse_args()
    acc = {}
    parse_pro(PRO, acc, [], set())
    OBJ.mkdir(parents=True, exist_ok=True)
    (OBJ / "probe.json").write_text(json.dumps(acc, indent=1) + "\n")
    if args.pr:
        for k in sorted(acc):
            print(k, "=", acc[k])


if __name__ == "__main__":
    main()
