#!/usr/bin/env python3
"""probe_pro.py -- derive the genuine hsmenuserviceprovider source set from
the qmake .pro/.pri files.

hsmenuserviceprovider is qmake-built (no MMP).  The genuine source set is
therefore the SOURCES/HEADERS/INCLUDEPATH/DEFINES/LIBS lists in its .pro and
the common.pri it includes -- NOT an invented list.  This probe walks the real
files (read-only) with a small qmake-scope state machine (the genuine/
hsdomainmodel probe recipe):

  * ``symbian: { ... }`` scopes are KEPT (the EABI .def we bind is the
    Symbian one); ``!symbian:``/win32/mac/testcase scopes are skipped.
  * ``include(x.pri)`` is followed relative to the including file's directory,
    recursively.
  * ``+=``, ``*=``, ``=`` and ``-=`` assignments are accumulated for
    SOURCES/HEADERS/INCLUDEPATH/DEFINES/LIBS, TEMPLATE and TARGET.UID3;
    ``\\\\`` continuations are joined; ``./src/*.cpp`` globs are expanded
    against the including file's directory.
  * ``scope::KEY = value`` (the .pro's ``symbian::TARGET.UID3`` quirk) is
    treated as a scoped assignment under that scope.
  * Unknown constructs (functions such as exportResources, CONFIG values,
    MMP_RULES) are ignored for the source set -- never used to invent sources.

Output: obj/probe.json (generated, never committed).  Usage:
  python3 genuine/hsmenuservice/probe_pro.py [--print]
"""
import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OBJ = HERE / "obj"
UPAPP = (HERE.parents[2] / "upstream-symbian"
         / "oss.FCL.sf.app.homescreen")
MODULES = {
    "hsmenuserviceprovider": (UPAPP / "homescreenapp" / "serviceproviders"
                              / "hsmenuserviceprovider"
                              / "hsmenuserviceprovider.pro"),
}

TRACKED = ("SOURCES", "HEADERS", "INCLUDEPATH", "DEFINES", "LIBS",
           "TEMPLATE", "MOBILITY")
ASSIGN = re.compile(r"^([A-Za-z0-9_.]+)\s*(\+=|\*=|-=|=)\s*(.*)$")
INCLUDE = re.compile(r"^\s*include\s*\(\s*([^)]+?)\s*\)\s*$")
SCOPED_STMT = re.compile(r"^(!?[A-Za-z0-9_.]+)::(.+)$")

# scope stack entries: (include_when_true, is_active)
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
    code = code.strip().rstrip(";")
    m = ASSIGN.match(code)
    if not m:
        return
    key, op, value = m.groups()
    if key == "TARGET.UID3":
        acc.setdefault("UID3", value.strip())
        return
    if key not in TRACKED:
        return
    toks = [t for t in value.split() if t and not t.startswith("$$")]
    vals = expand_globs(toks, base) if key in ("SOURCES", "HEADERS") else toks
    bucket = acc.setdefault(key, [])
    if op in ("+=", "*="):
        for v in vals:
            if v not in bucket:
                bucket.append(v)
    elif op == "-=":
        for v in vals:
            if v in bucket:
                bucket.remove(v)
    else:  # "=" -- plain assignment replaces
        bucket[:] = vals


def parse_pro(path, acc, stack, seen):
    path = path.resolve()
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
        # scope open: "symbian: {" / "!symbian:{" / "symbian: { ... }"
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
        # one-line scope: "symbian: DEFINES += X"
        cm = re.match(r"^(!?[\w.]+)\s*:\s*(.+)$", code)
        sm2 = SCOPED_STMT.match(code)
        if sm2 and sm2.group(1) in _SCOPE_TRUE | _SCOPE_FALSE:
            stack.append(sm2.group(1) in _SCOPE_TRUE)
            parse_stmt(sm2.group(2), acc, stack, base)
            stack.pop()
            continue
        if cm and cm.group(1) in _SCOPE_TRUE | _SCOPE_FALSE:
            stack.append(cm.group(1) in _SCOPE_TRUE)
            parse_stmt(cm.group(2), acc, stack, base)
            stack.pop()
            continue
        parse_stmt(code, acc, stack, base)


def probe(name, pro):
    acc = {}
    parse_pro(pro, acc, [], set())
    result = {
        "module": name,
        "pro": str(pro),
        "template": (acc.get("TEMPLATE") or [""])[0],
        "uid3": acc.get("UID3", ""),
        "sources": [p for p in acc.get("SOURCES", []) if p.endswith(".cpp")],
        "headers": [p for p in acc.get("HEADERS", []) if p.endswith(".h")],
        "includepath": acc.get("INCLUDEPATH", []),
        "defines": acc.get("DEFINES", []),
        "libs": acc.get("LIBS", []),
        "mobility": acc.get("MOBILITY", []),
    }
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print", action="store_true", help="print the probe JSON")
    args = ap.parse_args()
    OBJ.mkdir(parents=True, exist_ok=True)
    data = {n: probe(n, p) for n, p in MODULES.items()}
    (OBJ / "probe.json").write_text(json.dumps(data, indent=1) + "\n")
    for n, d in data.items():
        missing = [p for p in d["sources"] + d["headers"]
                   if not Path(p).exists()]
        print(f"[probe] {n}: template={d['template']} "
              f"{len(d['sources'])} sources, {len(d['headers'])} headers, "
              f"UID3={d['uid3']}, defines={d['defines']}, libs={d['libs']}, "
              f"missing={len(missing)}")
        if missing:
            for p in missing:
                print(f"    MISSING {p}")
    if args.print:
        print(json.dumps(data, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
