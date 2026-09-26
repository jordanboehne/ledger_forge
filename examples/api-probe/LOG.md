# Open-Meteo error and edge behaviour — research log

**Question:** What does the public Open-Meteo API actually return at the edges of valid input,
and where does that differ from what its messages say?

**End state:** every probed edge (bad variable, out-of-range days, out-of-range dates, bad
coordinates, recent archive hours) has a finding with the exact request and response, and each
disagreement between a message and the behaviour is either explained or carried as an open entry.

**Named failure states:** the API is unreachable; behaviour changes between runs so findings
cannot be reproduced; the answer depends on documentation that does not exist.

**Benchmark:** the live API, re-queried. A finding is checked by sending the same request again.

**Categories:** errors, ranges, grid, archive-data

**Budget:** 3 passes, 30 requests.

**Status:** active
**Last worked:** 2026-09-25

> Example thread shipped with Ledger Forge. Every request below was sent to the real API on
> 2026-09-25 from Berlin coordinates (52.52, 13.41). Responses are quoted, trimmed with `...`.

---

## Findings

### F-001 — An unknown variable returns HTTP 400 with a reason that exposes internal type names
- **status:** provisional
- **opened:** 2026-09-25
- **category:** errors
- **evidence:** `GET /v1/forecast?latitude=52.52&longitude=13.41&hourly=not_a_variable` returned HTTP
  400, body `{"error":true,"reason":"Invalid value: Cannot initialize SurfacePressureAndHeightVariable<...>
  from invalid String value not_a_variable"}`.
- **inference:** errors are a JSON object with `error` and `reason`, and the reason text is raw
  parser output, so client code should branch on `error`, never parse `reason`.
- **confidence:** high — one request, but the shape repeats in F-002, F-003 and F-005
- **next:** none — the shape is confirmed across four error types

### F-002 — forecast_days above 16 fails, and the message reports 16 instead of the value sent
- **status:** provisional
- **opened:** 2026-09-25
- **category:** ranges
- **evidence:** `forecast_days=17` and `forecast_days=30` both returned HTTP 400, reason `"Forecast
  days is invalid. Allowed range 0 to 16. Given 16."` `forecast_days=16` returned HTTP 200.
- **inference:** the message clamps the input to the maximum before printing it.
- **confidence:** medium — two failing values, both above the range
- **next:** send values below the range and far above it (C-001)

### F-003 — The archive starts at 1940-01-01, and its error message says so
- **status:** provisional
- **opened:** 2026-09-25
- **category:** ranges
- **evidence:** `GET archive-api.../v1/archive?...&start_date=1930-01-01&end_date=1930-01-01` returned
  HTTP 400, reason `"Parameter 'start_date' is out of allowed range from 1940-01-01 to 2026-09-25"`.
- **inference:** the upper bound is today's date, so the allowed range moves daily.
- **confidence:** medium — the upper bound was seen on one day only
- **next:** repeat the request on another day and check the upper bound moves

### F-004 — Forecast and archive snap the same coordinates to different grid points
- **status:** provisional
- **opened:** 2026-09-25
- **category:** grid
- **evidence:** the same input (52.52, 13.41) came back as `"latitude":52.52,"longitude":13.419998` from
  `/v1/forecast` and `"latitude":52.54833,"longitude":13.407822` from `/v1/archive`.
- **inference:** the two endpoints use different model grids, so a forecast and an archive series
  for "the same place" are about 3 km apart and should not be joined as one point.
- **confidence:** medium — one location tested
- **next:** test two more locations and compare the snapped offsets

### F-005 — Latitude outside ±90 returns HTTP 400 and echoes the value sent
- **status:** provisional
- **opened:** 2026-09-25
- **category:** errors
- **evidence:** `latitude=95` returned HTTP 400, reason `"Latitude must be in range of -90 to 90°.
  Given: 95.0."`
- **inference:** this message reports the real input, unlike F-002, so the two range checks are
  implemented differently.
- **confidence:** high — the input value appears verbatim in the response
- **next:** none

### F-006 — The "Given" value in the forecast_days error is the upper bound, not a clamp
- **status:** provisional
- **opened:** 2026-09-25
- **category:** ranges
- **evidence:** C-001: `forecast_days` of 18, 20, 100 and -1 all returned HTTP 400 with `"...Given 16."`.
  A clamp would have printed 0 for -1.
- **inference:** the message prints the maximum in the slot meant for the input, for any invalid
  value. F-002's evidence stands; its clamp theory does not.
- **confidence:** high — five invalid values, including one below the range
- **links:** supersedes F-002
- **next:** report upstream; check whether other range messages (hourly past_days) share the fault

---

## Blockers

### B-001 — Archive hours after "now" come back filled, and the data source for them is unknown
- **status:** open
- **opened:** 2026-09-25
- **category:** archive-data
- **evidence:** `/v1/archive` for 2026-09-24 to 2026-09-25 returned 48 hourly values, 0 null, queried at
  19:11 UTC on 2026-09-25, so four returned hours were still in the future. 2026-09-15 to 09-20
  (144 hours) and 2026-01-01 to 01-02 (48 hours) also had 0 null.
- **inference:** recent archive hours are filled from model forecasts, not observations, so the
  last few days of "history" may be revised later.
- **confidence:** low — inferred from values existing, not from any stated source
- **next:** find where the documentation states the archive's data source and delay

---

## Questions

### Q-001 — Is the forecast_days message a bug worth reporting, or documented behaviour?
- **status:** open
- **opened:** 2026-09-25
- **category:** errors
- **why it matters:** it decides whether F-006 goes upstream as an issue or into client code as a
  known quirk.
- **next:** search the project's issue tracker for "Forecast days is invalid"

---

## Challenges

### C-001 — Recompute F-002 with values below and far above the range
- **status:** open
- **opened:** 2026-09-25
- **category:** ranges
- **type:** recompute
- **target:** F-002
- **would falsify:** any of 18, 20 or 100 echoing the requested value, or 16 failing.
- **tried:** sent forecast_days 16, 18, 20, 100 and -1 at 19:22 UTC.
- **found:** 16 returned 200. The other four returned 400 with "Given 16." — including -1.
- **outcome:** held

---

## Status changes

| Date | Entry | From | To | Caused by |
|---|---|---|---|---|
| 2026-09-25 | C-001 | open | resolved | C-001 |
| 2026-09-25 | F-002 | provisional | superseded | F-006 |

---

## Stops

| Date | Trigger | Passes | What was established | Theory | What would unblock |
|---|---|---|---|---|---|
