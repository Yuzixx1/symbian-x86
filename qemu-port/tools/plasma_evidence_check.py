#!/usr/bin/env python3
"""Verify plasma evidence files against their /tmp/opencode sources.

Reads docs/evidence/README.md, extracts each copied file and its
/tmp/opencode source path, compares sha256 digests, prints PASS/FAIL
per file and a final RESULT. Exits 1 on any mismatch or missing file.
"""

import hashlib
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
README = REPO_ROOT / "docs" / "evidence" / "README.md"
ROW_RE = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if not README.is_file():
        print(f"FAIL README missing: {README}")
        return 1

    rows = []
    for line in README.read_text().splitlines():
        if not line.strip().startswith("|"):
            continue
        m = ROW_RE.match(line.strip())
        if not m:
            continue
        name, source = m.group(1), m.group(2)
        if name.lower() in ("file", "---") or set(name) <= {"-", " "}:
            continue
        rows.append((name, source))

    if not rows:
        print("FAIL no file rows parsed from README")
        return 1

    failed = 0
    for name, source in rows:
        copied = REPO_ROOT / "docs" / "evidence" / name
        src = Path(source)
        if not copied.is_file():
            print(f"FAIL {name}: missing copied file {copied}")
            failed += 1
            continue
        if not src.is_file():
            print(f"FAIL {name}: missing source {src}")
            failed += 1
            continue
        copied_digest = sha256(copied)
        src_digest = sha256(src)
        if copied_digest == src_digest:
            print(f"PASS {name} ({copied_digest[:16]}...)")
        else:
            print(f"FAIL {name}: sha256 mismatch")
            print(f"     copied: {copied_digest}")
            print(f"     source: {src_digest}")
            failed += 1

    print(f"RESULT: {'PASS' if failed == 0 else 'FAIL'} "
          f"({len(rows) - failed}/{len(rows)} files match)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
