# Bug register — {project}

**Question:** What defects are known in the things this project builds, and which of them
are fixed?

**End state:** every known defect is either closed by a bugfix, or open with a symptom
recorded at the moment it was observed. No defect lives only in a chat.

**Named failure states:** each acceptable if recorded — the defect is understood but not
worth fixing; the cause is unknown and the symptom is all there is; the fix is known but
blocked on a decision.

**Benchmark:** the behaviour of the thing itself. A bug is closed when the behaviour
changed, not when the reasoning about it changed.

**Categories:** pipeline-code, data-lineage, environment, relocated, uncategorized

**Budget:** none. The register is permanent and is not a thread that terminates.

**Status:** active
**Last worked:** YYYY-MM-DD

> This is the project's defect register. It exists so bugs do not get filed as findings,
> where they poison the trust tiers, and do not get filed as blockers, where they clog a
> queue meant for things that stop the work.
>
> **Every bug is recorded twice** — here, and in the thread that found it, under the same
> id. Ids are allocated HERE and reused verbatim in the thread. The same is true of every
> bugfix. `state.py` compares the two copies and fails the build when they disagree, which
> is what makes the duplication safe rather than a second source of truth.
>
> A bug is `open` or closed. It never takes a trust tier — the tiers rank claims, and a
> defect is not a claim. It may sit open indefinitely; nothing here is required to be
> urgent.
>
> A bugfix is written only when the fix has landed, so it is born `resolved`. It carries
> `links: fixes D-0XX`, and the same pass writes two status rows: one closing the bug,
> one closing the bugfix. Neither closes without the other.
>
> A defect that recurs is a **new bug** with a new id. It is not a reopen — the source may
> be different, and a reopened id hides that.

---

## Bugs

<!--
### D-001 — <one line: what misbehaves, in behavioural terms>
- **status:** open
- **opened:** YYYY-MM-DD
- **symptom:** what was observed. Command, input, the wrong output, the exact error.
  Observation only. No interpretation in this field.
- **cause:** the mechanism, one line, once it is known. Leave out until it is.
- **evidence:** where it was seen — file, line, run, snapshot.
- **links:** found in <thread> · related to F-0XX
- **next:** the specific thing that would fix or characterise it
-->

## Bugfixes

<!--
### R-001 — <one line: what changed>
- **status:** resolved
- **opened:** YYYY-MM-DD
- **fix:** what changed. File and nature of the change, not a diff.
- **verified:** how you know it works. "code parses" is a legitimate answer and a weak
  one — write it as what it is.
- **links:** fixes D-001
-->

---

## Decisions

<!-- A decision is prescribed knowledge: true because someone chose it.
### A-001 — <the rule, readable on its own>
- **status:** adopted
- **opened:** YYYY-MM-DD
- **category:** <one of the thread's categories>
- **decided by:** <who>
- **rationale:** <why>
- **rejected:** <options considered and dropped>
- **links:** supersedes A-00X · cites F-00X
-->

---

## Status changes

<!-- Effective status is read from HERE, not from the entry. Closing a bug takes two rows
     in the same pass, and the same two rows go in the thread's own log:

     | 2026-09-21 | D-001 | open | resolved | R-001 |
     | 2026-09-21 | R-001 | open | resolved | R-001 | -->

| Date | Entry | From | To | Caused by |
|---|---|---|---|---|

---

## Stops

| Date | Trigger | Passes | What was established | Theory | What would unblock |
|---|---|---|---|---|---|
