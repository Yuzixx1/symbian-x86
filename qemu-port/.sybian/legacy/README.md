# .sybian/legacy — retired card/dispatch/collect machinery (Generation 1)

Everything in this directory is a **retired, non-executing archive**. Nothing here runs
as part of any build, harness or gate, and `bin/` in this directory is not on any path.
It is kept only so the history is auditable. Nothing was deleted when it was retired —
files were moved here verbatim, so `git log --follow` and `git diff` still work once the
move is committed.

## What this generation was

A coordinator/worker card workflow, driven by two Python CLIs:

- `bin/coord` — `dispatch`, `collect`, `wave`, `status`, `ask`, `docs`. It wrote card
  JSON into `coordinator/cards/`, a brief into `workers/inbox/<card>.brief.md`, and
  tracked everything in `coordinator/state.json` (waves, dependencies, exclusivity).
- `bin/work` — `claim`, `submit`, `qemu-acquire`, `qemu-release`. It marked a card
  `in-progress`, and `submit` wrote a handoff report into `workers/outbox/` for
  `coord collect` to pick up and archive.

Intended loop: `coord dispatch` → `work claim` → worker edits `owned_paths` →
`work submit` → `coord collect` → next wave.

## When it was last actually used

Never, beyond one dispatch. The only activity ever recorded is the initial dispatch of
two cards, and the timestamps prove no further transition happened.

## Why it was retired

It was dead, not merely idle. The evidence is in this directory and is reproducible:

1. **No handoff was ever submitted.** The outbox was empty at retirement:
   `ls qemu-port/.sybian/workers/outbox` → no files. `work submit` is the only writer of
   `*.handoff.md`, and `coord collect` is the only consumer, so an empty outbox means the
   loop never completed a single cycle.
2. **The only handoff-looking file is a template, not a submission.** It is now at
   `coordinator/handoffs/card-A.example.handoff.md`. Its own contents give it away:
   it reports `What changed: abi/spec.json, abi/encoder.ts` and
   `Commands/RC: python3 -m pytest abi/ / 0` — paths and a test command that exist
   nowhere in this repo. It is an illustrative sample, not a record of work.
3. **Both cards never left `dispatched`.** `coordinator/cards/card-A.json` and
   `card-A-1.json` still read `"status": "dispatched"`, `"wave": 0`, with their original
   dispatch `updated_at` of `2026-10-29T19:33:05Z` and `2026-10-29T19:33:19Z`. `claim`
   would have written `in-progress`; `collect` would have written `complete`. Neither
   string appears anywhere in the archive.
4. **The state file is frozen at that same moment.** `coordinator/state.json` records
   `"wave": 0`, `"qemu_lock": null`, and both cards `dispatched` — i.e. the schema never
   advanced past the dispatch call.
5. **Every `status` field in the archived state is `dispatched`.** `cmd_claim` writes
   `status = "in-progress"` into both the card file and `state.json`; `cmd_submit`
   writes `"complete"`. Neither value appears in any state or card file:

   ```
   grep -n '"status"' qemu-port/.sybian/legacy/coordinator/cards/*.json \
                          qemu-port/.sybian/legacy/coordinator/state.json
   ```

   That prints four lines, all `"status": "dispatched"` (two card files, two entries in
   `state.json`). So neither of those subcommands ever ran to completion.
   (`grep -r` over the whole `legacy/` tree does hit `in-progress`/`complete`, but always
   inside the retired *scripts'* own source, or as the word `Status:` in the sample
   handoff — not in the data.)

   One thing that is *not* evidence, to save a future reader the false lead:
   `workers/inbox/` still holding both briefs proves nothing, because `claim` only reads
   the brief and never removes it.

### The state.json timestamp, stated precisely

Two values matter, because they differ:

- Working-tree `state.json` (the file as it was found when this archive was made):
  `"updated_at": "2026-11-23T20:15:36.925523+00:00"`.
- Committed `state.json` at `HEAD`:
  `"updated_at": "2026-10-29T19:33:19.912930+00:00"`.

So the file was modified once after it was committed — an `updated_at` bump to
2026-11-23 that was never committed and that changed nothing else: the diff is one line,
`wave` stays `0`, both cards stay `dispatched`, and `qemu_lock` stays `null`. Whatever
touched it did not run a dispatch, claim or collect cycle. Note also that
`2026-11-23` is *older* than the retirement you are reading about, and that the two
cards' own timestamps are from October. Verify with
`git diff HEAD -- qemu-port/.sybian/legacy/coordinator/state.json` (before the move is
committed, `git diff HEAD -- qemu-port/.sybian/coordinator/state.json`).

## What replaced it

Generation 2, which is what the live infrastructure actually is:

- **Direct delegated briefs** — work is handed to an agent as a written task, with the
  constraints inline, instead of being routed through cards, briefs and an inbox.
- **`flock` on `.sybian/qemu-slot.lock`** — a single exclusive lock serialising every
  QEMU boot, taken by the harness itself. There is no coordinator and no wave counter;
  the kernel arbitrates.

`bin/work qemu-acquire` / `qemu-release` are the last vestige of the old design trying
to manage that same lock through a coordinator. The live harnesses bypass this
generation entirely and call `fcntl.flock` on `qemu-slot.lock` directly. See
`.sybian/README.md`.

## Contents

| Path | What it is |
| --- | --- |
| `coordinator/state.json` | Frozen coordinator state: wave 0, both cards `dispatched`. |
| `coordinator/cards/card-A.json`, `card-A-1.json` | The two dispatched card definitions. |
| `coordinator/handoffs/card-A.example.handoff.md` | Illustrative sample handoff, never a real one. |
| `workers/inbox/card-A.brief.md`, `card-A-1.brief.md` | Dispatched briefs, never claimed. |
| `bin/coord` | Coordinator CLI (retired). |
| `bin/work` | Worker CLI (retired). |
| `opencode-skills/coordinator/`, `opencode-skills/worker/` | The two skill documents that taught this workflow (retired 2026-12-03). |

Left behind, still empty, for reference: `.sybian/coordinator/`, its `cards/`,
`handoffs/` and `waves/` subdirectories, and `.sybian/bin/`. The empty
`.sybian/workers/inbox/` and `.sybian/workers/outbox/` are also still in place — the
live layout keeps those directories, they simply have no producer left.

The two skill documents that taught this generation were retired with it on
2026-12-03: `qemu-port/.opencode/skills/coordinator/skill.md` and
`qemu-port/.opencode/skills/worker/skill.md` now live at
`opencode-skills/coordinator/` and `opencode-skills/worker/`. They documented
`/coord` and `/work` (dispatch, collect, claim, submit, `qemu-acquire`) and execute
nothing. They were moved rather than left in `.opencode/skills/` because they were
the last remaining place an agent could learn a card workflow exists.
