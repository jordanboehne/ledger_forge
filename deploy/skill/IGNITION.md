# research-ignition — the installable ignition skill

`SKILL.md` in this folder is the working protocol: how to write an entry, what the trust tiers
mean, where a bug goes. This file is different. It is the **ignition** skill — what a session
does in its first minute, before it knows anything — and it is packaged separately because it
has to be invocable by name at the start of a chat, before any file has been read.

Install it as an account or project skill under the name `research-ignition`. The body below
is the skill.

---

## Ask for the folder before reading anything

If the user has not named the research folder, ask once and stop:

> Which research folder? I need the path to the one holding `START-HERE.md` and `state.py`.

If they name a project rather than a folder, look for `<project>/research/`. Confirm it by
checking `START-HERE.md`, `state.py` and at least one `<thread>/LOG.md` are present. If they are
not, say so and ask — do not improvise a reading order from whatever files are there.

If the folder is on the user's computer and the session cannot reach it, say so plainly and
stop. Never summarize research state from memory or from documents elsewhere in the project.

## Read `START-HERE.md`, and follow its read order

The folder's `START-HERE.md` is the only place the read order is written. Read it first, then
do exactly what its §1 says. This skill does not restate the order, so it cannot disagree with
the folder it is reading. If `START-HERE.md` is missing, say so and stop.

## Do not orient from anything else

- **Not a thread's `LOG.md`.** Logs are append-only and full of superseded claims that
  `STATE.md` deliberately withholds. Open one to append, to record a status change, or to read
  a single tombstoned entry you have a specific reason to revisit.
- **Not a handoff, status or summary document elsewhere in the project.** Those are
  hand-maintained and go stale the moment a pass runs. If one disagrees with the generated
  views, the views are right — say so in your reply so the user can fix or delete the other file.
- **Not `generated_files/`**, unless a log entry cites a specific artifact you need.

## Report the actionable set

Lead with what can be acted on, not a tour of the project. Name the folder you read and the
date the views were generated, so the user can see you read the right thing and how fresh it
is. Then:

- **The critical path** — which open blocker gates the most other work, by id and thread.
  The router's blocker order is **exposure**, not criticality: it counts citations, and a
  pass that wrote several entries *about* a blocker pushes it to the top without any work
  resting on it. Use that list as a starting point, then check the entries.
- **Open questions reserved for the user**, quoted, with what each blocks. The logs mark these
  deliberately; surface them rather than deciding for them.
- **Entries under "depended on but never attacked"** — other entries rest on these and nobody
  has tried to break them. The format's own advice is to attack those first.
- **Anything the aggregate flags**: stale next steps, entry-health problems, a challenge
  survival rate that suggests the tests were never trying. `ROUTER.md` collects these under
  "Advisories" and `state.py --check` prints them as `NOTE` lines.
- **Findings that earned a tier and were never given it.** `--check` names them. Promotion is
  a judgement, so it is a note rather than a failure — but an unread note is how a project
  ran three days with its only qualifying finding still marked unproven.

Check each `next` you are about to recommend against the tombstones first. A next step written
when a blocker opened can have been completed by a later finding; the entry is immutable and
says nothing about that. `STATE.md` flags the case where the stale step cites an id, and
cannot flag one written in prose.

## Every pass ends the same way

As `START-HERE.md` §1 step 7 says. `--check` prints every advisory as a `NOTE` line.
