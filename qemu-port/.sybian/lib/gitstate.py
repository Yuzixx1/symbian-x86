"""Tree and kernel hashing — the provenance half of run.json (design §2.2,
§2.6 substrate). Everything here is read-only against the tree and fails
soft: the caller (lib/run.py) treats any exception as a warning, never as a
reason to refuse the run.
"""
import hashlib
import os
import subprocess
from pathlib import Path

PORT = Path(__file__).resolve().parents[2]
MAX_FILE = 32 << 20  # skip dirt larger than this; images are reproducible


def _git(args):
    return subprocess.run(["git"] + args, cwd=PORT, capture_output=True,
                           text=True, timeout=60)


def git_head():
    r = _git(["rev-parse", "--short", "HEAD"])
    return r.stdout.strip() if r.returncode == 0 else None


def dirty_paths():
    """tracked-dirty ∪ untracked, collapsed dirs included, relative to
    PORT. Raises RuntimeError if git itself fails."""
    r = _git(["status", "--porcelain", "-unormal", "--", "."])
    if r.returncode != 0:
        raise RuntimeError(f"git status failed: {r.stderr.strip()[:200]}")
    paths = []
    for line in r.stdout.splitlines():
        if len(line) < 4:
            continue
        code, path = line[:2], line[3:]
        if code == "!!":
            continue
        path = path.strip().strip('"')
        if " -> " in path:  # rename: both halves are dirty state
            old, new = path.split(" -> ", 1)
            paths += [old.strip('"'), new.strip('"')]
        else:
            paths.append(path)
    return [p.removeprefix("qemu-port/") for p in paths]


def _hash_line(rel):
    """One 'sha256  path' line for a dirty path; '-' marks a path git
    reports but that is absent (a deletion) so the snapshot records it too."""
    p = PORT / rel
    try:
        if not os.path.isfile(p):
            return f"-  {rel}", False
        if p.stat().st_size > MAX_FILE:
            return None, True
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return f"{h.hexdigest()}  {rel}", False
    except OSError:
        return None, True


def snapshot_tree(run_dir):
    """Write tree.sha256 ("sha256  path" lines, '-' for deletions) into the
    run dir and return the summary. tree_sha256 is the sha256 of that file,
    so a verdict is bound to an exact tree without git history (no commits
    allowed).

    Every path git reports individually (tracked-dirty ∪ untracked files)
    is always hashed in full — those are the actual edits. Collapsed
    untracked directories (the genuine/ staging bulk, >100k files) are
    walked in sorted order and only fill the remaining budget, so the walk
    terminates early. The selection is deterministic run to run.
    """
    entries = dirty_paths()
    cap = int(os.environ.get("SYBIAN_TREE_MAX_FILES", "2000"))
    direct = sorted(e for e in entries if not e.endswith("/"))
    dir_entries = sorted(e for e in entries if e.endswith("/"))
    lines, skipped = [], 0
    for rel in direct[:cap]:
        line, skip = _hash_line(rel)
        if line:
            lines.append(line)
        skipped += skip
    budget = cap - len(lines)
    if budget > 0 and dir_entries:
        expanded, truncate = [], False
        for rel in dir_entries:
            for dirpath, dirnames, filenames in os.walk(PORT / rel):
                dirnames.sort()          # deterministic traversal
                for fn in sorted(filenames):
                    expanded.append(
                        (Path(dirpath) / fn).relative_to(PORT).as_posix())
                    if len(expanded) >= budget * 2:
                        truncate = True
                        break
                if truncate:
                    break
            if truncate:
                break
        for rel in sorted(set(expanded))[:budget]:
            line, skip = _hash_line(rel)
            if line:
                lines.append(line)
            skipped += skip
    body = "\n".join(lines) + "\n"
    (run_dir / "tree.sha256").write_text(body)
    return {"tree_sha256": hashlib.sha256(body.encode()).hexdigest(),
            "dirty_count": len(entries), "hashed": len(lines),
            "skipped": skipped, "truncated": len(lines) >= cap}


def kernel_sha256():
    """Hash of the binary under test. Default: the bootable ISO (the primary
    deliverable). SYBIAN_KERNEL_IMAGE points elsewhere; None if absent."""
    path = Path(os.environ.get("SYBIAN_KERNEL_IMAGE")
                or (PORT / "build" / "symbian-grub.iso"))
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
