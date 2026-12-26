# <Thread name> — research log

<!-- Fill the header fields before starting. They are what make the thread stoppable.
     Status is one of: active | stopped | complete -->

**Question:** <the one sentence being answered>

**End state:** <what "done" looks like, stated so it can be checked without judgement>

**Named failure states:** <the ways this is allowed to fail; each one, characterized, is a
successful outcome>

**Benchmark:** <the grounded thing findings are checked against — a validated source, a
known-good sample, a reference implementation, a figure from a primary record. "None" is a
valid answer, but say so: a thread with no benchmark produces claims nobody can confirm>

**Categories:** <3-8 low-cardinality topics this thread's entries sort into, comma
separated - e.g. database, resume, outreach. These are partition keys, not labels: a reader
asking about one should be able to open that slice and skip the rest. Every entry declares
exactly one.>

**Budget:** <max attempts / targets / passes before a mandatory stop>

**Status:** active
**Last worked:** <YYYY-MM-DD>

> Read `../START-HERE.md` before adding entries. Evidence and inference are separate fields.
> Entries are append-only; status changes go in the table at the bottom, which is where
> effective status lives — never edit an entry's status field after the fact.
> Run `python3 ../state.py` at the end of every pass.

---

## Findings

<!-- Copy this block for each entry. Entries inside an HTML comment are ignored by
     state.py, so these placeholders do not count and do not consume ids.

### F-001 — <one-line claim, readable on its own>
- **status:** open
- **opened:** YYYY-MM-DD
- **evidence:** what was observed. Command, input, status code, count, exact error.
  Observation only, no interpretation.
- **inference:** what it probably means, stated so it could be shown wrong.
- **category:** <one of the thread's declared categories>
- **confidence:** high | medium | low   (a qualifier may follow the term)
- **detail:** <only if justified: one sentence on why the compressed entry is insufficient,
  then the path - create it with `state.py --detail <thread> <ID> --why "..."`>
- **attestation:** <only if it rests on an external document of record>
- **links:** resolves B-00X · supersedes F-00X · refutes F-00X
- **next:** the specific thing that would test this

-->

---

## Blockers

<!--

### B-001 — <one-line statement of the obstacle>
- **status:** open
- **opened:** YYYY-MM-DD
- **evidence:**
- **inference:** the theory. Required at open time, not at resolution.
- **confidence:** high | medium | low
- **links:** blocked-by B-00X
- **next:**

-->

---

## Questions

<!--

### Q-001 — <one-line question>
- **status:** open
- **opened:** YYYY-MM-DD
- **why it matters:**
- **next:**

-->

---

## Challenges

<!-- A challenge is a typed attack on an entry, recorded whether it holds or breaks.
     Promotion needs them (START-HERE.md §5): provisional -> unfalsified needs one that
     held and was grounded; unfalsified -> load-bearing needs TWO THAT HELD OF DIFFERENT
     TYPES, at least one grounded. Two attacks of the same kind fail together, which is
     why the kinds have to differ.

     type is one of:
       grounded (can promote):
         primary     go to the primary source behind the claim - does it say what was claimed?
         recompute   redo the arithmetic or rerun the request from the evidence - does it hold?
         currency    is it still true, and as of when?
         replicate   reproduce the observation independently
       intrinsic (never promotes alone):
         scope       does it generalise as stated - sample, geography, timeframe?
         alternative is there another explanation for the same evidence?

### C-001 — <what was attacked and by what means>
- **status:** open
- **opened:** YYYY-MM-DD
- **type:** recompute
- **target:** F-00X
- **would falsify:** the result that would have broken the claim, written before trying
- **tried:** exactly what was attempted
- **found:** what it turned up
- **outcome:** held | broke | inconclusive   (what happened to the TARGET, not to this attempt)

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

<!-- Effective status is read from HERE, not from the entry. One row per change, naming the
     entry that caused it. Closing a blocker: write the finding that carries the evidence
     with `links: resolves B-00X`, then add the row.

     Date is YYYY-MM-DD. To is one of:
     open provisional unfalsified load-bearing attested relocated
     resolved superseded withdrawn abandoned standing adopted voided.
     Both are validated - run `python3 ../state.py --check`. -->

| Date | Entry | From | To | Caused by |
|---|---|---|---|---|

---

## Stops

<!-- One row every time the thread stops. A stop with a theory is a successful outcome. -->

| Date | Trigger | Passes | What was established | Theory | What would unblock |
|---|---|---|---|---|---|
