# qemu-port/.sybian — live coordination infrastructure

**There is no card workflow any more.** There is no coordinator, no dispatcher, no
inbox, no outbox, no wave counter. If a brief or a skill tells you to run
`coord dispatch`, `work claim` or `work submit`, it is stale — that generation is
retired and archived under [`legacy/`](legacy/README.md).

What actually exists here is a run wrapper, one lock file, one log directory,
and an archive.

## 1. `qemu-slot.lock` — the QEMU slot

`qemu-port/.sybian/qemu-slot.lock` is the single global mutex for running QEMU in this
repo. It is a plain file used **only** as an `flock` target; it is currently zero bytes
and its contents are never read or written.

Protocol: open the file, take `fcntl.flock(fd, LOCK_EX)`, hold it for the entire
boot + injection + capture window, release on exit. That is the whole protocol. Creating
the file with `open(path, "a")` first is normal — the file existing is not a lock, the
`flock` is.

Rules that follow from it:

- **Never** wrap a lock-taking harness in your own `flock` on the same file; the second
  `flock` self-deadlocks. `tools/r1_morning_gate.py` is explicitly documented as running
  its stages one after another *without* an outer lock for this reason.
- **Never delete, truncate, replace or `rm` the lock file.** It is live infrastructure.
  Replacing the inode silently breaks mutual exclusion for everyone already holding it.
- If you need to run several harnesses, run them serially and let each take the lock;
  do not hold the lock yourself.

Harnesses that take the lock (`LOCK = PORT / ".sybian" / "qemu-slot.lock"`):

| Harness | How |
| --- | --- |
| `tools/r1_plasma_desktop_test.py` | Defines `LOCK`; all plasma probes import it. |
| `tools/r1_plasma_idle_probe.py` | `import r1_plasma_desktop_test as desktop`, flocks `desktop.LOCK`. |
| `tools/r1_plasma_contacts_probe.py` | Same, via `desktop.LOCK`. |
| `tools/r1_plasma_nav_stress.py` | Same, via `desktop.LOCK`. |
| `tools/r1_plasma_screens_probe.py` | Same, via `h.LOCK`. |
| `tools/r1_display_test_visual.py` | Own `LOCK` constant + self-lock helper. |
| `tools/r1_guishell_visual.py` | Own `LOCK` constant + self-lock helper. |
| `tools/r1_genuine_first_pixel_test.py` | Own `LOCK` constant. |
| `tools/r1_genuine_gui_boot_test.py` | Own `LOCK` constant. |
| `tools/r1_genuine_s60_launch_test.py` | Own `LOCK` constant. |
| `tools/r1_s60_phone_ui_test.py` | Own `LOCK` constant. |
| `tools/r1_morning_gate.py` | Takes nothing itself; runs the above serially. |

Most of these are dry-run by default and print the `flock(...)` they *would* take; a real
boot requires their explicit real-mode flag.

## 2. `runlogs/`

Scratch output from past harness/apply runs — plain `.log` files
(`s2_apply.log`, `s2_apply2.log`, `s2_apply3.log` at the time of writing). They are
evidence/receipts, not configuration, and nothing reads them automatically. Append new
run output here rather than inventing a new log location; treat existing files as
append-only history.

## 3. `bin/syb` + `lib/` — the run wrapper (coordination design, Step 1)

`bin/syb` is the single entry point for any command that uses the QEMU slot
(`docs/COORDINATION_SYSTEM_DESIGN.md` §2.0–§2.2). It wraps a command without
modifying it:

```
.sybian/bin/syb run -- python3 tools/r1_s60_phone_ui_test.py
.sybian/bin/syb run [--keep-images] [--expected "one line"] -- CMD [ARGS...]
```

Per invocation it: takes `flock` on `qemu-slot.lock` (unless the command
takes it itself — see below), creates `.sybian/runs/<run_id>/` (durable,
gitignored) and `/tmp/opencode/runs/<run_id>/` (volatile: images, guest logs,
QMP socket; exported to the child as `SYBIAN_RUN_DIR`), records the tree
state (`tree.sha256`) and the kernel image hash, tees the child's
stdout+stderr to `harness.out`, and writes `verdict.json` (verdict, counts,
rows, exit code, hashes, warnings). `run_id` is
`<card>.<UTCstamp>.<kernel_sha8>`. Boundary with `runlogs/` above: runlogs
keeps apply-script receipts; **boot runs live in `.sybian/runs/`** with their
volatile half under `/tmp/opencode/runs/`.

Lock protocol notes (design §2.1):

- The lock file's content is irrelevant; `.sybian/runs/.holder.json` is the
  human-readable holder record — **descriptive only, possibly stale, never
  consulted for correctness**. No stale-lock takeover code exists: flock is
  released by the kernel on process death.
- `syb` refuses (exit 75, naming the holder and the alternatives) when the
  slot stays busy past the wait budget, or when a foreign
  `qemu-system-i386` is already running.
- **Classification before locking:** if the wrapped command's own source
  flocks `qemu-slot.lock` (the harnesses in the table above), `syb` takes
  **no** lock and lets the child own it. When `syb` itself holds the lock it
  exports `SYBIAN_SLOT_HELD=1`, so an adopted harness (design step 2) skips
  its own lock instead of self-deadlocking; a `syb` wrapped in a `syb`
  honours the same variable.
- Fail-open on infrastructure, fail-loud on verdict: if `syb` itself cannot
  lock or write, the command still runs and the failure is shouted on
  stderr and recorded in `verdict.json`'s `warnings`.

Knobs (environment):

| Variable | Default | Meaning |
| --- | --- | --- |
| `SYBIAN_SLOT_WAIT` | `900` | seconds to wait for the slot before refusing |
| `SYBIAN_NO_WAIT` | `1` | set to fail immediately when the slot is busy |
| `SYBIAN_RUNS_KEEP` | `5` | retention: how many runs `.sybian/runs/` keeps |
| `SYBIAN_TREE_MAX_FILES` | `2000` | cap on files hashed into `tree.sha256` |
| `SYBIAN_KERNEL_IMAGE` | `build/symbian-grub.iso` | binary hashed into `run_id`/`verdict.json` |
| `SYBIAN_AGENT` | `$USER` | holder name recorded in `.holder.json` |
| `SYBIAN_SLOT_LOCK` | `.sybian/qemu-slot.lock` | lock path override — for testing the wrapper only, never for real boots |

**Retention:** after each run `syb` prunes `.sybian/runs/` down to the
`SYBIAN_RUNS_KEEP` (default 5) most recent runs — **except** any run whose
`run_id` is cited anywhere under `docs/` or `.sybian/evidence/`; referenced
evidence is never pruned.

## 4. `legacy/` — retired Generation 1

`.sybian/legacy/` holds the old card/dispatch/collect machinery (`coord`, `work`,
`coordinator/state.json`, the two card JSONs, the two briefs, a sample handoff). It is
moved, not deleted, and it executes nothing. The reasoning and the verifiable evidence
that it was dead are in [`legacy/README.md`](legacy/README.md).

Empty directories left in place from that generation: `bin/`, `coordinator/`
(and its `cards/`, `handoffs/`, `waves/`), `workers/inbox/`, `workers/outbox/`.
Nothing writes to them.

## 5. Other files

`wstop_edited_backup.cpp` is an untracked scratch backup of a source file, unrelated to
coordination. It is not referenced by any build or harness.

## How work is coordinated now

Direct delegated briefs — a written task naming the paths, constraints and verification
steps — plus `bin/syb` (§3), which takes `flock` on `qemu-slot.lock` to serialise
anything that boots QEMU and records per-run evidence. No card, no dispatch, no
handoff file, no wave.
