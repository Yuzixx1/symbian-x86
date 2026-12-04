"""Run orchestration: run dir, snapshot, tee, verdict.json, retention.

Design: docs/COORDINATION_SYSTEM_DESIGN.md §2.0–§2.2, §2.7 (Step 1).

Fail-open on infrastructure, fail-loud on verdict: if syb itself cannot
lock or write, the command still runs (a broken wrapper must never make an
existing boot fail harder). If the verdict cannot be recorded, that is
shouted on stderr and into every record that was written.
"""
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import gitstate
import slot

PORT = Path(__file__).resolve().parents[2]
RUNS = PORT / ".sybian" / "runs"
VOLATILE = Path("/tmp/opencode/runs")   # socket-safe length (design §2.1.6)
FLAT = Path("/tmp/opencode")
REFUSAL_RC = 75
OUT_CAP = 8 << 20
_RES = re.compile(r"RESULT:\s*(PASS|FAIL|SKIP|BLOCKED)\b\s*(.*)$")
_ROW = re.compile(r"\[(PASS|FAIL|SKIP|BLOCKED|INFO)\]\s*(.*)$")


def _utc():
    return datetime.now(timezone.utc)


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _note(msg):
    print(f"syb: {msg}", file=sys.stderr, flush=True)


def _warn(msg):
    print(f"syb: WARNING: {msg}", file=sys.stderr, flush=True)


def _write_json(path, obj):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1) + "\n")
    tmp.replace(path)


def _card(cmd):
    """Run-id card: the harness file's stem when the command names one
    (e.g. `python3 tools/r1_s60_phone_ui_test.py` -> r1_s60_phone_ui_test),
    else argv[0]'s basename. Real cards arrive with `syb claim` (step 3)."""
    name = None
    for arg in cmd[:6]:
        p = Path(arg)
        if p.suffix and p.is_file():
            name = p.stem
            break
    if not name:
        name = Path(cmd[0]).name
        if name.endswith(".py"):
            name = name[:-3]
    out = "".join(c if (c.isalnum() or c in "-_") else "_" for c in name)[:24]
    return out or "cmd"


def _verdict(buf, rc):
    """Parse the teed output for RESULT:/[PASS] rows (the harnesses' own
    vocabulary: PASS/FAIL/SKIP/BLOCKED) and combine with the exit code."""
    counts = {"pass": 0, "fail": 0, "skip": 0, "blocked": 0}
    rows, results, notes = [], [], []
    for line in buf.decode("utf-8", "replace").splitlines():
        s = line.strip()
        m = _RES.match(s)
        if m:
            results.append(s)
            continue
        m = _ROW.match(s)
        if m and m.group(1) != "INFO":
            status, rest = m.group(1), m.group(2).strip()
            name = rest.split(":", 1)[0].strip() or s
            counts[status.lower()] += 1
            rows.append({"name": name[:200], "status": status})
    if results:
        verdict = _RES.match(results[-1]).group(1)
        verdict_source = "stdout"
    elif rows:
        verdict = "FAIL" if (counts["fail"] or counts["blocked"]) else "PASS"
        verdict_source = "stdout-rows"
    else:
        verdict = "PASS" if rc == 0 else "FAIL"
        verdict_source = "exit_code"
        notes.append("no RESULT:/[row] lines captured; "
                     "verdict inferred from exit code alone")
    if verdict == "PASS" and (counts["fail"] or counts["blocked"]):
        notes.append("rows contain FAIL/BLOCKED but the last RESULT line "
                     "says PASS — inspect harness.out")
    first_fail = next((r["name"] for r in rows
                       if r["status"] in ("FAIL", "BLOCKED")), None)
    return {"verdict": verdict, "verdict_source": verdict_source,
            "counts": counts, "rows": rows, "result_lines": results,
            "first_failure": first_fail, "verdict_notes": notes}


def _flat_snapshot():
    snap = {}
    try:
        for e in os.scandir(FLAT):
            if e.name == "runs":
                continue
            try:
                snap[e.name] = e.stat(follow_symlinks=False).st_mtime
            except OSError:
                pass
    except OSError:
        pass
    return snap


def _flat_new(before, started_ts):
    after = _flat_snapshot()
    changed = []
    for name, mtime in after.items():
        if (name not in before or mtime > before[name]) and mtime >= started_ts - 1:
            changed.append(name)
    return sorted(changed)


def _referenced(ids):
    """Run ids cited anywhere under docs/ or .sybian/evidence/ (the doc and
    ledger namespaces). Such runs are never pruned."""
    found, needles = set(), [i.encode() for i in ids]
    for root in (PORT / "docs", PORT / ".sybian" / "evidence"):
        if not root.is_dir():
            continue
        for p in root.rglob("*"):
            try:
                if not p.is_file() or p.stat().st_size > (20 << 20):
                    continue
                data = p.read_bytes()
            except OSError:
                continue
            for i, raw in zip(ids, needles):
                if raw in data:
                    found.add(i)
    return found


def _prune():
    keep = int(os.environ.get("SYBIAN_RUNS_KEEP", "5"))
    if not RUNS.is_dir():
        return
    dirs = [d for d in RUNS.iterdir() if d.is_dir()]
    if len(dirs) <= keep:
        return

    def _key(d):
        rj = d / "run.json"
        try:
            return rj.stat().st_mtime if rj.is_file() else d.stat().st_mtime
        except OSError:
            return 0.0

    dirs.sort(key=_key, reverse=True)
    victims = dirs[keep:]
    protected = _referenced({d.name for d in victims})
    removed = 0
    for d in victims:
        if d.name in protected:
            continue
        shutil.rmtree(d, ignore_errors=True)
        removed += 1
    _note(f"retention: keep={keep} pruned={removed} "
          f"referenced-kept={len(protected & {d.name for d in victims})}")


def _refuse_busy(busy, timeout):
    h = busy.holder or {}
    _note(f"REFUSED — QEMU slot busy for {int(busy.elapsed)}s "
          f"(budget {int(timeout)}s).")
    print(f"  holder: agent={h.get('agent', '?')} card={h.get('card', '?')} "
          f"run={h.get('run_id', '?')} pid={h.get('pid', '?')} "
          "(descriptive, possibly stale)\n"
          f"  alternatives:\n"
          f"    - read the holder's run dir: {RUNS / str(h.get('run_id', '?'))}\n"
          f"    - do non-boot work now, retry later\n"
          f"    - raise the budget: SYBIAN_SLOT_WAIT=1800 syb run …\n"
          f"    - or fail fast: SYBIAN_NO_WAIT=1",
          file=sys.stderr, flush=True)


def _refuse_foreign(found):
    _note("REFUSED — a foreign QEMU is already running (the slot is one "
          "physical resource):")
    for pid, cwd, cmd in found:
        print(f"  pid={pid} cwd={cwd} cmd={cmd}", file=sys.stderr)
    print("  If this is wrong, run the command unwrapped and say so in the "
          "run notes.", file=sys.stderr, flush=True)


def main(args):
    keep_images, expected = False, None
    while args and args[0].startswith("--") and args[0] != "--":
        a = args.pop(0)
        if a == "--keep-images":
            keep_images = True
        elif a == "--expected":
            if not args:
                print("syb: --expected needs a value", file=sys.stderr)
                return 2
            expected = args.pop(0)
        else:
            print(f"syb: unknown option {a}", file=sys.stderr)
            return 2
    if args and args[0] == "--":
        args.pop(0)
    if not args:
        print("usage: syb run [--keep-images] [--expected TEXT] -- "
              "COMMAND [ARGS...]", file=sys.stderr)
        return 2
    cmd = args

    t0 = _utc()
    agent = os.environ.get("SYBIAN_AGENT") or getpass.getuser()
    card = _card(cmd)
    harness = " ".join(cmd)
    warnings = []

    kernel_sha = head = None
    try:
        kernel_sha = gitstate.kernel_sha256()
        head = gitstate.git_head()
    except Exception as exc:
        warnings.append(f"hash preflight failed: {exc}")
        _warn(warnings[-1] + " (continuing)")
    base = f"{card}.{t0:%Y%m%dT%H%M%SZ}.{(kernel_sha or 'noimg')[:8]}"
    run_id, n = base, 2
    have_dir = True
    try:
        RUNS.mkdir(parents=True, exist_ok=True)
        while True:  # exclusive mkdir: same-second runs cannot share a dir
            try:
                run_dir = RUNS / run_id
                os.mkdir(run_dir)
                break
            except FileExistsError:
                run_id, n = f"{base}.{n}", n + 1
        tmp_dir = VOLATILE / run_id
        tmp_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        have_dir, run_dir, tmp_dir = False, None, None
        warnings.append(f"run dir unavailable: {exc}")
        _warn("running WITHOUT a durable record: " + warnings[-1])

    tree = {}
    if have_dir:
        try:
            tree = gitstate.snapshot_tree(run_dir)
        except Exception as exc:
            warnings.append(f"tree snapshot failed: {exc}")
            _warn(warnings[-1] + " (continuing)")
        try:
            _write_json(run_dir / "run.json", {
                "run_id": run_id, "agent": agent, "card": card,
                "harness": harness, "argv": cmd,
                "started_at": _iso(t0), "expected": expected,
                "git_head": head, "kernel_sha256": kernel_sha,
                "tree_sha256": tree.get("tree_sha256"),
                "dirty_count": tree.get("dirty_count"),
                "tmp_dir": str(tmp_dir)})
            (run_dir / "cmdline").write_text(harness + "\n")
        except OSError as exc:
            warnings.append(f"run.json write failed: {exc}")
            _warn(warnings[-1] + " (continuing)")

    fd, slot_mode = None, "wrapper"
    if slot.ancestor_holds():
        slot_mode = "ancestor"      # an outer syb already holds the slot
    elif slot.self_locks(cmd):
        slot_mode = "child"         # the command flocks the slot itself
    if slot_mode == "wrapper":
        timeout = 0.0 if os.environ.get("SYBIAN_NO_WAIT") == "1" else \
            float(os.environ.get("SYBIAN_SLOT_WAIT", "900"))
        try:
            fd = slot.acquire(agent, card, run_id, harness, timeout)
        except slot.SlotBusy as busy:
            _refuse_busy(busy, timeout)
            return REFUSAL_RC
        except (OSError, ValueError) as exc:
            slot_mode = "unlocked"
            warnings.append(f"slot lock unavailable: {exc}")
            _warn(warnings[-1] + " — running UNLOCKED (fail-open)")

    foreign = slot.foreign_qemu()
    if foreign:
        _refuse_foreign(foreign)
        if fd is not None:
            slot.release(fd)
        return REFUSAL_RC

    env = dict(os.environ)
    env["SYBIAN_RUN_ID"] = run_id
    if tmp_dir:
        env["SYBIAN_RUN_DIR"] = str(tmp_dir)
    if fd is not None:
        env["SYBIAN_SLOT_HELD"] = "1"
    _note(f"run {run_id}: slot={slot_mode}, durable={run_dir or 'none'}, "
          f"tree={tree.get('tree_sha256', '?')[:12]}, "
          f"kernel={kernel_sha[:12] if kernel_sha else 'missing'}")

    flat_before, out, started_ts = _flat_snapshot(), bytearray(), t0.timestamp()
    tee_path = run_dir / "harness.out" if have_dir else None
    wall0 = time.monotonic()
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, env=env)
    except OSError as exc:
        _note(f"cannot exec {harness}: {exc}")
        if fd is not None:
            slot.release(fd)
        return 127
    try:
        if tee_path is not None:
            with open(tee_path, "wb") as tee:
                for chunk in iter(lambda: proc.stdout.read(8192), b""):
                    tee.write(chunk)
                    tee.flush()
                    sys.stdout.buffer.write(chunk)
                    sys.stdout.buffer.flush()
                    if len(out) < OUT_CAP:
                        out.extend(chunk[:OUT_CAP - len(out)])
        else:
            for chunk in iter(lambda: proc.stdout.read(8192), b""):
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
                if len(out) < OUT_CAP:
                    out.extend(chunk[:OUT_CAP - len(out)])
        rc = proc.wait()
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    finally:
        if fd is not None:
            slot.release(fd)
    elapsed = time.monotonic() - wall0

    if tmp_dir and not keep_images:
        gone = []
        for pat in ("*.img", "*.vdi"):
            for p in tmp_dir.glob(pat):
                try:
                    p.unlink()
                    gone.append(p.name)
                except OSError:
                    pass
        if gone:
            _note("deleted image(s) at exit (default; --keep-images to keep): "
                  + ", ".join(gone))
    stray = _flat_new(flat_before, started_ts)
    if stray:
        msg = ("ARTIFACTS UNNAMESPACED — the command wrote to the flat "
               f"/tmp/opencode dir: {', '.join(stray[:8])}")
        _warn(msg)
        warnings.append(msg)

    verdict = _verdict(bytes(out), rc)
    if not have_dir:
        _warn("NO verdict.json possible (no run dir) — the verdict exists "
              f"only here: {verdict['verdict']} (exit={rc})")
        return rc
    record = dict(verdict)
    record.update({
        "run_id": run_id, "agent": agent, "card": card, "harness": harness,
        "argv": cmd, "exit_code": rc,
        "kernel_sha256": kernel_sha, "tree_sha256": tree.get("tree_sha256"),
        "git_head": head, "dirty_count": tree.get("dirty_count"),
        "started_at": _iso(t0), "finished_at": _iso(_utc()),
        "elapsed_s": round(elapsed, 2), "expected": expected,
        "slot_mode": slot_mode, "harness_out": str(tee_path),
        "run_dir": str(run_dir),
        "tmp_dir": str(tmp_dir) if tmp_dir else None,
        "warnings": warnings})
    try:
        _write_json(run_dir / "verdict.json", record)
    except OSError as exc:
        _warn(f"FAILED to write verdict.json ({exc}) — verdict "
              f"{verdict['verdict']} exit={rc} run={run_id} is NOT durably "
              "recorded")
    _note(f"run {run_id}: exit={rc} verdict={record['verdict']} "
          f"pass/fail={verdict['counts']['pass']}/{verdict['counts']['fail']} "
          f"-> {run_dir / 'verdict.json'}")
    try:
        _prune()
    except Exception as exc:
        _warn(f"retention prune failed: {exc}")
    return rc
