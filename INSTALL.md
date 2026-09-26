# Deploying this template

## What deploys, and what does not

```
ledger_forge/
├── deploy/              EVERYTHING a project receives, copied wholesale
│   ├── state.py           the tool
│   ├── tests/             its tests, run before a deployment is accepted
│   ├── START-HERE.md      the way in: read order, method, stop rule — the only copy
│   ├── ROUTER.md          the map        (template, filled by state.py)
│   ├── STATE.md           the detail     (template, filled by state.py)
│   ├── entries.csv        queryable      (template, filled by state.py)
│   ├── skill/             SKILL.md the protocol, IGNITION.md the first minute
│   ├── _template/         thread skeleton
│   └── _bug-template/     project bug-register skeleton
├── install.sh           the installer
├── INSTALL.md           this file
├── README.md            the repo's front page
├── LICENSE
└── CHANGELOG.md
```

**`install.sh` copies `deploy/` and nothing else.** That is the enforcement: what ships is a
property of the layout, not of the installer staying in step with a list. A file in the root
cannot reach a project by accident.

To add something to every future deployment, put it in `deploy/`. To keep something for the
tool, leave it in the root. There is no third option and no per-file rule to remember.

To run the tool's own tests from the repo root:

```
python3 deploy/tests/test_state.py
```

## Usage

```
./install.sh /path/to/project              # -> /path/to/project/research
./install.sh /path/to/project notes        # -> /path/to/project/notes
```

The script copies only what a deployment needs, runs the tests, and fills in the shipped
`ROUTER.md`, `STATE.md` and `entries.csv`. Those three ship as **templates, not as generated
output** — each says in its first lines that it has never been generated and describes what
belongs in it. They exist so that every file the read order names is there from the first
minute: a `START-HERE.md` pointing at a file that does not exist teaches a reader to
improvise, and a reader who improvises opens a log. `install.sh` refuses to finish if the
placeholder text is still in them afterwards. No dependencies — Python 3 standard library only. `state.py` discovers threads by
looking for `<dir>/LOG.md`, so it does not care where the folder lives or what it is called.

**Use the script rather than `cp -r`.** A plain recursive copy also drags in the repo files (`README.md`, `INSTALL.md`,
`LICENSE`, `CHANGELOG.md`, this installer), which mean nothing inside a project.

Then, once:

1. **Register it in the project's entry document** — whatever a session reads first
   (`CLAUDE.md`, `README.md`). One line: research lives in `research/`, and
   `research/START-HERE.md` is the way in. Do not restate its read order there. Do not point anyone at a handoff or status document: a hand-maintained
   summary goes stale the moment a pass runs, and two of them disagreeing is worse than
   neither.
2. **Install the skills** if the runtime supports them — see `skill/README.md`.
   `SKILL.md` is the protocol for working a pass. `IGNITION.md` is the first minute, and
   is installed separately under the name `research-ignition` so a chat can call it before
   any file has been read.

---

## Pre-flight checklist

Answer these four before a thread is worth opening. Three of them are things this system
**cannot** work out for you, and a thread started without them will loop no matter how good
the record-keeping is.

### 1. What is the target state?

Written so it can be checked without judgement. "Every X has either a working Y or a logged
reason it never will" is checkable. "Understand X" is not.

Test it by asking: *could a stranger read this and the log, and say yes or no?* If answering
needs your opinion, it is not an end state yet.

### 2. What would failure look like?

Name the specific ways this is allowed to fail — the endpoint does not exist, it is
authenticated, the address is not derivable, the data was never collected. Each one, when
characterized, is a **successful outcome**.

This is the field people skip, and skipping it is why agents grind. With no legitimate way to
fail, every dead end reads as "try another angle," so it does, forever.

### 3. Do you have a source of truth to compare against?

A validated source, a known-good sample, a reference implementation, a figure from a primary
record. This is the **benchmark**, and it is what turns an agent from a generator into a
checker — the mode it is far more reliable in.

`None` is a legitimate answer for genuinely unmapped ground. Write it down explicitly, so the
thread's claims get read as provisional rather than verified.

### 4. Do you have seed documents?

Anything that already exists: partial docs, a vendor PDF that covers half the surface, an old
script, notes from a previous chat, someone's forum post.

**Partial documentation is an input, not a disqualifier.** The rule is only that *complete*
documentation makes this tool unnecessary — read the docs instead. Partial documentation is
the best possible starting condition for a thread: it establishes findings for free and
usually names the blockers before you hit them.

Seed from whatever you have before the first pass. See *Seeding* below.

---

## Starting a thread

```
cp -r research/_template research/<thread-name>
```

Fill the four header fields. This is the part worth ten real minutes:

| Field | What makes it good |
|---|---|
| **Question** | One sentence. If it needs two, it is two threads |
| **End state** | Checkable without judgement. "Every X has either a working Y or a logged reason it never will" is checkable; "understand X" is not |
| **Named failure states** | The ways this is allowed to fail. Each one, characterized, is a successful outcome. Naming them up front is what lets an agent stop without feeling it failed you |
| **Benchmark** | The grounded thing findings get checked against. `none` is valid, but write it, so claims are read as provisional |
| **Budget** | A ceiling in the units the work actually consumes — targets, platforms, passes, attempts. Set it before starting, when you are not invested |

An end state that cannot be checked mechanically will not stop a loop no matter how well the
rest is written. That is the single most common reason this system fails to help.

---

## Seeding

Before an agent starts, seed the log from what the project already contains — prior
artifacts, scripts, half-finished output, notes from earlier chats. Work already done and
never written down is the most common reason a thread repeats itself.

Seeding is itself a good first task to hand an agent: *read everything in `<folder>`, and
write a log entry for every fact it establishes, every obstacle it implies, and every
question it leaves open. Evidence must cite the file. Do not investigate anything yet.*

Partial documentation seeds especially well. A vendor doc that covers three of eight cases
gives you three findings and, usually, a blocker naming the other five — which is a far
better first pass than an agent probing blind.

---

## Running it

Two ways to put the protocol in front of an agent:

- **`START-HERE.md`** — point the agent at it. It holds the read order, the method and the
  stop rule; nothing else restates them. Good for a runtime with no skill support.
- **`skill/SKILL.md`** — install it once and the protocol loads itself whenever research work
  starts. See `skill/README.md`. Better for ongoing work; it removes the step you will
  eventually forget.

Neither *enforces* anything — both are instructions in context. The only thing that can fail
a pass is `python3 state.py --check`, which exits nonzero on a violation. Gate a pre-commit
hook or CI step on it if you want the protocol enforced rather than instructed.

The loop:

```
read STATE.md  →  append to the LOG  →  record status changes  →  run state.py
   (context)        (new entries)         (what changed)           (new context)
```

Across a long session or many sessions, that is the whole memory system. The agent
memorizes nothing. Context comes from a file that holds only live material; history stays in
a file that is never edited; the first is rebuilt from the second on demand.

---

## Maintenance

- `python3 state.py` regenerates `STATE.md` and `entries.csv`. Run it at the end of every
  pass. `entries.csv` is one row per entry across all threads — query it for how long
  blockers stay open, which threads close what they open, whether opening theories hold.
- `python3 state.py --check` validates and exits nonzero on a violation: unfilled headers,
  duplicate ids, blockers with no theory, open entries with no next step, claimed resolutions
  with no status row, status rows naming entries that do not exist, a stale `STATE.md`.
- **Never edit `STATE.md`.** It is overwritten.
- **Never edit a log entry.** Status changes go in the Status changes table.
- If `STATE.md` shows entries under **Entry health**, fix those before the next pass. An
  open blocker with no theory, or a resolution claimed without a status row, is the exact
  shape of a thread that is about to start looping.
- When a thread's end state is met, set its header `Status: complete` and stop. A complete
  thread stays in place as the record of how that ground was covered.


## The two registers

`_bug-template/LOG.md` is the **deliverable**: `install.sh` copies it into every deployment as
`<deployment>/bugs/LOG.md`, with the project name substituted. That register holds defects in
what the project builds.

A defect in the tool itself (`state.py`, the protocol, the installer) goes in this repo's
GitHub Issues, not in a project's register.

## Carrying a deployment's fix back

If you change `state.py`, the tests, `START-HERE.md`, `skill/` or `_bug-template/` inside a
deployment, open an issue or a pull request against `deploy/` here. Never send back a
deployment's threads, `bugs/LOG.md` or generated views: those are its research, not the tool.
