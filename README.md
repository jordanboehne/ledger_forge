# Ledger Forge

Keeps an AI agent's research state in files, so you can start a new chat
without losing where you were.

Plain markdown plus one Python script. No dependencies.

## What it does

- **Easy restarts.** A cold chat resumed full research state in 9 model
  calls, at ~143k tokens of context. (Measured, one run.)
- **Lower total cost.** Switching chats often cuts total token spend by
  about 20%. (Modelled from measured per-call figures across four sessions.)
- **Loss you control.** In two long sessions, context per call leveled off
  near 375k while the chat kept going, so older history was being dropped.
  With a log, what survives a switch is what passed `--check`. (Plateau
  measured, n=2; the cause is inferred.)

It's loaded by a skill, so chats about anything else pay nothing for it.

---

## The problem

An agent working a hard problem across a long session poisons its own context.

It re-derives the same conclusions it reached an hour ago, because nothing recorded them. It
re-tries approaches that already failed, because a failure that produced no output left no
trace. It reads its own superseded reasoning as current and builds on it. Each pass, the
proportion of its context that is stale grows, and the quality of its work degrades while the
token spend climbs.

None of that is a model failure. It is a **record-keeping failure**. The agent has no durable
place to put what it learns, so it carries everything in a context window that was never
designed to be a database — and the one thing a context window does badly is tell you which
of two contradictory claims is the newer one.

## What this solves, and what it does not

Context engineering has several legs. This is **one** of them: the documentation.

It does **not** substitute for a clear target state and clear failure states. Those must be
defined by you, in advance, before an agent starts. This system gives an agent somewhere to
put what it finds and a way to know what is still true. It cannot tell it what "done" means.

An end state that cannot be checked without judgement will not stop a loop no matter how good
the record-keeping is. That is the most common way this fails to help, and no amount of
tooling fixes it.

## Who it is for

Someone who **knows what is needed, and what it must not be, but is unsure how to get there —
and cannot provide clear documentation, because none exists.**

That is the whole target. If you can already describe the path, you do not need this. If you
cannot describe the destination either, nothing here will save you.

## When to use it

Use it when you are doing novel research on something you genuinely do not understand: an
undocumented API, an unfamiliar data source, a system whose behaviour you can only learn by
probing it, a question nobody has written up.

**Do not use it when you already have good documentation. Read the documentation.** It is
better than a documentation-generation system, and it is already true. This tool exists for
the case where that option does not exist.

*Partial* documentation is different — it is an input, not a disqualifier. A vendor doc
covering three of eight cases seeds a thread with three findings and usually a blocker naming
the other five, which beats probing blind. Seed from whatever exists, then research the
remainder.

Also skip it for execution work with a known path. The overhead only pays for itself when the
ground is genuinely unmapped.

---

## How it works

Four files, one loop.

```
read ROUTER.md → read STATE.md → append to the LOG → record status changes → run state.py
    (the map)      (the detail)     (new entries)       (what changed)        (both, rebuilt)
```

**`LOG.md`** — one per research thread. Append-only. Every entry is typed:

| | | |
|---|---|---|
| `F-###` | Finding | Something now known to be true. **Negative findings count** — "this endpoint does not exist" is a result |
| `B-###` | Blocker | Something preventing progress. **Every blocker carries a theory from the moment it is opened**, not from when it is resolved |
| `Q-###` | Question | Unresolved, not currently blocking |
| `A-###` | Decision | True because someone chose it: who, why, and what was turned down. Never a tested claim |

Each entry keeps **evidence** and **inference** in separate fields. Evidence is what was
observed — a command, a status code, a count, an exact error. Inference is what it probably
means. The two have completely different shelf lives, and once they are mixed into a
paragraph, no later session can tell which was which. That separation is the core of the
format.

**`STATE.md`** — generated, never written. It carries the **complete record of everything
still open**, evidence included, with the id and line number of each entry. Everything
closed — resolved blockers, superseded findings, withdrawn claims — collapses to a one-line
tombstone.

That asymmetry is the mechanism. The risk in a long thread is not a missing fact, it is a
**stale** one. Tombstoning makes it structurally impossible for a superseded claim to reach
an agent's context, without deleting the history, which stays in the log for the case where
the delta matters. Everything live, in full. Everything dead, by name only.

**`ROUTER.md`** — generated, never written. The same entries as one line each: id, thread,
line number, what it says, what it rests on, what rests on it, plus the tombstones and
whatever the checker flagged. It stays small enough for a single read however long the
project runs, which `STATE.md` does not — a finding leaves `STATE.md` only by being
superseded, so the file grows with every claim that turns out to be right. The map is read
first and the detail second. A row in it is an address, not evidence: act on the entry it
points at, never on the summary.

**`state.py`** — rebuilds `ROUTER.md` and `STATE.md` from the logs, materialises
`entries.csv`, and validates. Stdlib only.

```
python3 state.py            regenerate ROUTER.md, STATE.md and entries.csv
python3 state.py --check    exit 1 on a violation; NOTE lines never fail a build
python3 tests/test_state.py run the tests
```

`--check` also prints a `NOTE` for every finding whose surviving falsification attempts have
earned a trust tier it was never given. Promotion is a judgement, so it is a note rather than
a failure — but nothing else in the system will tell you, and a tier nobody takes is a ladder
nobody climbs.

**`entries.csv`** — one row per entry across every thread: id, thread, type, status, opened,
changed, **days_open**, confidence, confidence_note, what closed it, what it acts on,
incompleteness, line, title. The markdown is for reading; this is for querying. How long do
blockers stay open? Which threads close as much as they open? Do theories written at open
time hold up? Those are questions about your own research process, and they need a table.

Every field the table is likely to be grouped or sorted by is a controlled vocabulary or a
validated format, enforced by `--check`: ids, statuses, ISO dates, and confidence. A
qualifier written after a confidence term is split into `confidence_note` rather than
polluting the column.

### Nothing is ever edited to become true

Entries are written once and stay as written, wrong inference included. Only *status* changes,
and status changes in exactly one place: a table at the bottom of the log.

Closing a blocker takes a **new finding** carrying the evidence, with `links: resolves B-007`.
`--add` writes the status row for you; by hand it is a second step:

```
| 2026-09-21 | B-007 | open | resolved | F-012 |
```

Step one without step two is caught: a finding claiming a resolution with no matching row is
flagged as drift, and the blocker stays open and visibly contested. A claimed fix and a
recorded fix are different things, and the gap between them is how a log quietly goes wrong.

An entry that was sound and later proved wrong is `withdrawn`, naming what overturned it. One that was
only filed wrong is `voided`, with a reason, and leaves every view. `--add` refuses most of those up front.

Stale findings work the same way — a fuller derivation is a new entry with
`links: supersedes F-004`, not an edit.

### A characterized failure is a successful outcome

Every thread header names its failure states up front, and the stop rule makes them
first-class:

- **No-new-information stop** — two consecutive passes add no new finding and close no blocker
- **Repeat stop** — about to try an approach already logged under another name
- **Budget stop** — the stated ceiling is spent

On any stop, the agent writes what it tried, what it established including negative results,
its best structural theory of the blocker and what would falsify it, what would unblock it,
and ranked next options. "I couldn't find anything" is not a stop condition — it means the
failure was never characterized.

This is what converts an infinite loop into a hypothesis you can act on.

---

## Where it goes

Copy the folder into a project and rename it `research/`. It is a container for ongoing
research, sitting alongside whatever else the project holds:

```
<project>/
├── <the project's own files>
└── research/
    ├── START-HERE.md      the way in: read order, method, stop rule
    ├── ROUTER.md          DERIVED map
    ├── STATE.md           DERIVED detail
    ├── state.py
    ├── _template/
    └── <thread-name>/
        ├── LOG.md
        └── (artifacts)    probe scripts, captured responses
```

Then add one line to whatever document a session reads first: *research lives in `research/`,
and `research/START-HERE.md` is the way in — it names the read order.* Do not point anyone at
a handoff or status document kept by hand: it goes stale the moment a pass runs, and a reader
who finds two accounts of the state has no way to tell which is current.

It carries no conventions of its own beyond its START-HERE.md, so it can sit inside a project that
has its own document rules without colliding with them.

### More than one line of research

A bucket holds as many threads as you want; `STATE.md` aggregates them and scopes each
separately. The question is not how many threads you have — it is **whether they share
evidence.**

- **Threads that cite each other's findings belong in one bucket.** Splitting them loses the
  links, and two agents then re-derive the same thing in parallel, which is the exact failure
  this exists to prevent.
- **Independent lines of research are better off in separate buckets** — a separate copy per
  project area, each with its own loop.

Size used to be the deciding argument here: `STATE.md` grows with every finding that is not
overturned, and one too long to read in a single pass had quietly become the context-poisoning
problem again. `ROUTER.md` takes most of the force out of that. The map stays readable at any
size, and a session that reads the map first can read the detail in sequential ranges without
losing the shape of the work. So split on **evidence**, not on length: separate buckets when
the threads genuinely do not cite each other, one bucket when they do, however large it gets.

---

## Known behaviour that looks like a bug and is not

Each of these was probed deliberately. They are documented rather than fixed, because the
fix would cost more than the problem.

- **Type comes from the id prefix, not the section heading.** A `B-001` written under
  `## Findings` is treated as a blocker. The sections are for humans; the prefix is the data.
- **An entry heading must stay on one line.** A wrapped heading keeps only the first line as
  the title. Fields wrap freely; headings do not.
- **A thread is any subdirectory containing a `LOG.md`.** There is no registration step, so a
  stray copied folder becomes a thread. `_template` is the only name excluded.
- **`ROUTER.md`, `STATE.md` and `entries.csv` are overwritten without warning.** They are
  views. Anything you write into them is lost on the next run, by design. A fresh deployment
  ships all three as placeholders that say so and describe what belongs in them, so the files
  the read order names always exist; the first `state.py` run replaces them.
- **Status and confidence are lowercased and trimmed**, so `  OPEN  ` is accepted as `open`.
  Vocabulary is enforced; whitespace and casing are not worth failing over.

## Limitations

Worth knowing before you adopt it.

- **Compliance is instructed, not guaranteed.** `skill/SKILL.md` makes the protocol reliably
  *invoked*, and `--check` can *fail* a pass once you gate a hook or CI step on it — but
  between those two, an agent can still write a shallow entry or skip a step. The detector
  catches structural violations, not indifference.
- **Entry quality is not checked, only entry completeness.** `state.py` can tell that a
  blocker has no theory. It cannot tell that the theory is bad.
- **The end-state problem is unsolved and human.** See above.
- **Single writer.** Two agents appending to one log concurrently will conflict. There is no
  locking.
- **No cross-thread links.** Ids are scoped to a thread by design; a finding in one thread
  cannot formally resolve a blocker in another.
- **Markdown parsing is by convention.** The format is forgiving, but an entry that departs
  from the field names will be read as incomplete or skipped. `--check` catches the cases
  that matter; a field name typo shows up as the field being missing, not as a typo.
- **Validation covers structure, not substance.** It can tell that a blocker has a theory and
  that a date is a date. It cannot tell that the theory is wrong or the date is the wrong
  day.

## Design notes

The format borrows its structure from dimensional modelling, because the problem turned out
to be the same one: keep an immutable record of what happened, and derive every current view
from it rather than editing state in place.

- **The log is a fact table.** Append-only, one entry per observation, never edited after the
  fact. `STATE.md` and `entries.csv` are views over it — both fully derivable, both
  regenerated rather than maintained.
- **Status is a slowly-changing dimension.** The entry is immutable; the Status changes table
  carries the history; effective status is the latest row naming that entry. Nothing is
  updated in place, so a wrong call made in week one stays visible next to the correction
  that replaced it.
- **Evidence and inference are separate fields because lineage matters.** One is measured,
  one is derived, and a consumer has to be able to tell which is which. Collapsing them is
  the single most damaging thing you can do to a record like this.
- **Drift detection is a reconciliation test.** A finding claiming `resolves B-007` with no
  corresponding status row is a referential integrity failure, and `--check` fails on it,
  along with duplicate ids, status rows naming entries that do not exist, and a stale view.
- **The build is idempotent.** Rebuild from an empty directory and get the same output. The
  views hold no state the logs do not.

Tests are in `tests/`, standard library, no runner to install.

## Prior art

The pieces are not new. Lab notebooks, architecture decision records, RFC logs and issue
trackers with dependency links all contribute something here, and the F/B/Q typing is a
straightforward application of ideas those established long ago.

What I have not seen done this way is the combination of three things aimed specifically at
agent context: a **derived working-context file** that carries open entries in full and
tombstones the rest; **drift detection between a claimed resolution and a recorded one**; and
treating a **characterized failure as a first-class success state** with the stop rule to
produce it.

## Getting started

```
cp -r ledger_forge <project>/research
cd <project>/research && python3 state.py
cp -r _template <thread-name>
```

Fill the thread header — question, end state, named failure states, benchmark, budget — then
either install `skill/SKILL.md` or point the agent at `START-HERE.md`.

`INSTALL.md` carries the pre-flight checklist worth answering before a thread is worth
opening: what the target state is, what failure would look like, whether you have a source of
truth to compare against, and what seed documents exist. Three of those four are things this
system cannot work out for you.
