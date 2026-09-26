---
name: research-log
description: Work a Ledger Forge thread under the F/B/Q log protocol. Use whenever working inside a research/ folder that contains state.py and START-HERE.md, when resuming open-ended investigation, or when asked to log research findings, close a blocker, supersede a finding, or check whether a thread should stop.
---

# Research log protocol

**Read `research/START-HERE.md` and follow it.** It is the only place the read order, the
entry format, the trust tiers, where an entry goes, and the stop rule are written. This skill
deliberately does not restate any of them, so there is nothing here to drift out of date.

Three things this skill adds, because they concern invoking the protocol rather than the
protocol itself:

- If `START-HERE.md` is missing, stop and say so. Do not reconstruct the method from
  `STATE.md`, a thread log, or memory.
- If any other file — this one included — gives a read order or a rule that disagrees with
  `START-HERE.md`, `START-HERE.md` wins. Say so in your reply so the other file gets fixed.
- A skill does not enforce anything. `python3 state.py --check` does, and a pass is not
  finished until it runs clean.
