# Research — router

**Derived file. Do not edit.** Regenerated with `STATE.md` by `python3 state.py`.

Generated 2026-09-25 from 2 threads.

## What this is

Every entry in the project as one line: its id, where it lives, what it rests on,
and what rests on it. It is the map. `STATE.md` is the same entries in full and is
far larger.

Read order and method: `START-HERE.md`. It is the only place they are written.

**A one-line summary is not evidence.** Do not act on a row. Act on the entry the
row points at. The line exists so you know which entries are worth the read.

Ids are numbered per thread, so `B-004` exists in more than one. The thread
column is part of the address; a bare id is not.

`STATE.md` remains the fuller context when you want many live entries at once, and
carries the evidence, inference, confidence and next step this file omits.

---

## Open blockers — the queue

Ordered by **exposure**: how many live entries cite each one, so how much is
affected if it turns out to be wrong. That is not the same as the critical
path. A pass that thinks hard about a blocker and writes several entries
about it raises that blocker up this list without any work having come to
rest on it (B-024). Read the top of the list as "most cited", and decide the
critical path from the entries themselves.

| id | thread | cat | cost | line | what it says | rests on | holds up |
|---|---|---|---:|---:|---|---|---|
| `B-001` | api-probe | archive-data | 533 | 99 | Archive hours after "now" come back filled, and the data source for them is unknown | — | — |

## Open questions — reserved for the user

These are not yours to answer. Surface them; do not decide them.

| id | thread | cat | cost | line | what it says | rests on | holds up |
|---|---|---|---:|---:|---|---|---|
| `Q-001` | api-probe | errors | 173 | 115 | Is the forecast_days message a bug worth reporting, or documented behaviour? | F-006 | — |

## Findings, by trust then newest

`provisional` means recorded and untested — read it as unproven.
`unfalsified` and `load-bearing` mean attempts were made to break it and
failed. `attested` rests on an external document rather than on reasoning.


### provisional

| id | thread | cat | cost | line | what it says | rests on | holds up |
|---|---|---|---:|---:|---|---|---|
| `F-006` | api-probe | ranges | 450 | 83 | The "Given" value in the forecast_days error is the upper bound, not a clamp | C-001 F-002 | Q-001 |
| `F-005` | api-probe | errors | 286 | 72 | Latitude outside ±90 returns HTTP 400 and echoes the value sent | F-002 | F-001 |
| `F-004` | api-probe | grid | 440 | 61 | Forecast and archive snap the same coordinates to different grid points | — | — |
| `F-003` | api-probe | ranges | 392 | 51 | The archive starts at 1940-01-01, and its error message says so | — | F-001 |
| `F-001` | api-probe | errors | 539 | 29 | An unknown variable returns HTTP 400 with a reason that exposes internal type names | F-002 F-003 F-005 | — |

## Closed — do not reopen, do not re-derive

Resolved, superseded and withdrawn entries. They are here so a next step
written months ago can be checked against what has happened since.

| id | thread | status | what it said |
|---|---|---|---|
| `F-002` | api-probe | superseded | forecast_days above 16 fails, and the message reports 16 instead of the value sent |
