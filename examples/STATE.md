# Research — state

**Derived file. Do not edit.** Regenerate with `python3 state.py` from `research/`.
The logs are the fact; this is the view. If something here reads wrong, the log is
wrong — fix it there and re-run.

Generated 2026-09-25 from 2 threads.

## How to use this file

This file carries the **complete record of everything still open**, evidence included.
Closed, resolved and superseded entries appear only as one-line tombstones — that is
deliberate, so a long-running thread does not feed you a log full of stale claims.

Read order and method: `START-HERE.md`. It is the only place they are written.

---

| Thread | Status | F | open B | open D | open Q | trusted | chal | standing | closed | Last worked | Entry health |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| [api-probe](api-probe/LOG.md) | active | 5 | 1 | 0 | 1 | 0 | 1 | 0 | 2 | 2026-09-25 | clear |
| [bugs](bugs/LOG.md) | active | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | YYYY-MM-DD | clear |

**Totals across threads:** 6 findings · 1 blockers · 1 questions.

---

## api-probe

**Question:** What does the public Open-Meteo API actually return at the edges of valid input, and where does that differ from what its messages say?

**End state:** every probed edge (bad variable, out-of-range days, out-of-range dates, bad coordinates, recent archive hours) has a finding with the exact request and response, and each disagreement between a message and the behaviour is either explained or carried as an open entry.

**Named failure states:** the API is unreachable; behaviour changes between runs so findings cannot be reproduced; the answer depends on documentation that does not exist.

**Benchmark:** the live API, re-queried. A finding is checked by sending the same request again.

**Budget:** 3 passes, 30 requests.

**Source:** `api-probe/LOG.md` · **next free ids:** F-007, B-002, Q-002

### Open blockers — do not re-derive these

#### B-001 — Archive hours after "now" come back filled, and the data source for them is unknown
`api-probe/LOG.md:99` · status **open** · opened 2026-09-25 · confidence low (inferred from values existing, not from any stated source)

- **category:** archive-data
- **evidence:** `/v1/archive` for 2026-09-24 to 2026-09-25 returned 48 hourly values, 0 null, queried at 19:11 UTC on 2026-09-25, so four returned hours were still in the future. 2026-09-15 to 09-20 (144 hours) and 2026-01-01 to 01-02 (48 hours) also had 0 null.
- **inference:** recent archive hours are filled from model forecasts, not observations, so the last few days of "history" may be revised later.
- **next:** find where the documentation states the archive's data source and delay

### Current findings

Ranked by trust. `provisional` means recorded and untested — most entries live here and should be read as unproven. `unfalsified` and `load-bearing` mean attempts were made to break it and failed, which is not the same as true. `attested` rests on an external document rather than on reasoning. A `*` marks an intrinsic attempt, which never promotes on its own.

#### F-006 — The "Given" value in the forecast_days error is the upper bound, not a clamp
`api-probe/LOG.md:83` · status **provisional** · opened 2026-09-25 · confidence high (five invalid values, including one below the range) · supersedes F-002 · **depended on by 1** (Q-001)

- **category:** ranges
- **evidence:** C-001: `forecast_days` of 18, 20, 100 and -1 all returned HTTP 400 with `"...Given 16."`. A clamp would have printed 0 for -1.
- **inference:** the message prints the maximum in the slot meant for the input, for any invalid value. F-002's evidence stands; its clamp theory does not.
- **next:** report upstream; check whether other range messages (hourly past_days) share the fault

#### F-005 — Latitude outside ±90 returns HTTP 400 and echoes the value sent
`api-probe/LOG.md:72` · status **provisional** · opened 2026-09-25 · confidence high (the input value appears verbatim in the response) · **depended on by 1** (F-001)

- **category:** errors
- **evidence:** `latitude=95` returned HTTP 400, reason `"Latitude must be in range of -90 to 90°. Given: 95.0."`
- **inference:** this message reports the real input, unlike F-002, so the two range checks are implemented differently.
- **next:** none

#### F-004 — Forecast and archive snap the same coordinates to different grid points
`api-probe/LOG.md:61` · status **provisional** · opened 2026-09-25 · confidence medium (one location tested)

- **category:** grid
- **evidence:** the same input (52.52, 13.41) came back as `"latitude":52.52,"longitude":13.419998` from `/v1/forecast` and `"latitude":52.54833,"longitude":13.407822` from `/v1/archive`.
- **inference:** the two endpoints use different model grids, so a forecast and an archive series for "the same place" are about 3 km apart and should not be joined as one point.
- **next:** test two more locations and compare the snapped offsets

#### F-003 — The archive starts at 1940-01-01, and its error message says so
`api-probe/LOG.md:51` · status **provisional** · opened 2026-09-25 · confidence medium (the upper bound was seen on one day only) · **depended on by 1** (F-001)

- **category:** ranges
- **evidence:** `GET archive-api.../v1/archive?...&start_date=1930-01-01&end_date=1930-01-01` returned HTTP 400, reason `"Parameter 'start_date' is out of allowed range from 1940-01-01 to 2026-09-25"`.
- **inference:** the upper bound is today's date, so the allowed range moves daily.
- **next:** repeat the request on another day and check the upper bound moves

#### F-001 — An unknown variable returns HTTP 400 with a reason that exposes internal type names
`api-probe/LOG.md:29` · status **provisional** · opened 2026-09-25 · confidence high (one request, but the shape repeats in F-002, F-003 and F-005)

- **category:** errors
- **evidence:** `GET /v1/forecast?latitude=52.52&longitude=13.41&hourly=not_a_variable` returned HTTP 400, body `{"error":true,"reason":"Invalid value: Cannot initialize SurfacePressureAndHeightVariable<...> from invalid String value not_a_variable"}`.
- **inference:** errors are a JSON object with `error` and `reason`, and the reason text is raw parser output, so client code should branch on `error`, never parse `reason`.
- **next:** none — the shape is confirmed across four error types

### Open questions

#### Q-001 — Is the forecast_days message a bug worth reporting, or documented behaviour?
`api-probe/LOG.md:115` · status **open** · opened 2026-09-25

- **category:** errors
- **why it matters:** it decides whether F-006 goes upstream as an issue or into client code as a known quirk.
- **next:** search the project's issue tracker for "Forecast days is invalid"

### Challenges

1 falsification attempts · 1/1 survived · 0 falsified their target. An outcome describes what happened to the TARGET, never to the attempt.

| id | means | grounded | target | outcome | would have falsified it |
|---|---|---|---|---|---|
| C-001 | recompute | yes | F-002 | survived | any of 18, 20 or 100 echoing the requested value, or 16 failing. |

### Closed — tombstones

Detail withheld on purpose. Open the log at the cited line only if you
have a specific reason to revisit one.

| id | status | caused by | line | title |
|---|---|---|---|---|
| C-001 | resolved | C-001 | 127 | Recompute F-002 with values below and far above the range |
| F-002 | superseded | F-006 | 41 | forecast_days above 16 fails, and the message reports 16 instead of the value sent |

---

## bugs

**Question:** What defects are known in the things this project builds, and which of them are fixed?

**End state:** every known defect is either closed by a bugfix, or open with a symptom recorded at the moment it was observed. No defect lives only in a chat.

**Named failure states:** each acceptable if recorded — the defect is understood but not worth fixing; the cause is unknown and the symptom is all there is; the fix is known but blocked on a decision.

**Benchmark:** the behaviour of the thing itself. A bug is closed when the behaviour changed, not when the reasoning about it changed.

**Budget:** none. The register is permanent and is not a thread that terminates.

**Source:** `bugs/LOG.md` · **next free ids:** F-001, B-001, Q-001, D-001

---
