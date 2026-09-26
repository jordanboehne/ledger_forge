# Example: api-probe

A real research thread, run against the public Open-Meteo API on 2026-09-25. Every request and
response in it was actually sent and received.

What to look at:

- `api-probe/LOG.md` — the ledger. Findings, a blocker, a question and a challenge, each with
  evidence and inference in separate fields.
- **F-002 → C-001 → F-006** — a finding whose theory was attacked, survived on its evidence, and
  was superseded when the attack turned up a better explanation. That is the loop the tool exists
  for.
- `ROUTER.md` and `STATE.md` — what `state.py` generated from the log. A new chat reads these
  instead of the log.

To run it yourself, install the tool into a scratch project, copy `api-probe/` into its
`research/` folder, and run `python3 state.py && python3 state.py --check`.
