# Changelog

## v1.1.0 (2026-12-26)

Built from using it on a larger project than it was made for.

- **Decisions (`A`).** Entries that are true because someone chose them: who decided, why, and what was turned down.
  The router lists the ones in force.
- **`voided`**, for an entry that was filed wrong. It leaves every view and nothing may rest on it. `--voided` lists them.
- **`withdrawn` means one thing now:** a sound claim that was later overturned. It has to name the entry that did it.
- **`--add` refuses a malformed entry** and writes nothing: undeclared category, missing field, over a cap. `--draft` overrides.
- **`--add` closes what its links say it closes**, so the status row is no longer a second step.
- `--add` takes the decision and bug fields. `--version` prints the version.

**Upgrading:** replace `state.py`, `START-HERE.md`, `tests/`, `_template/` and `_bug-template/`. Your logs stay as they are. To file
decisions in an existing thread, add a `## Decisions` section above `## Status changes`. A withdrawal dated 2026-12-26 or later with no
cause entry now fails `--check`.

## v1.0.0 (2026-09-25)

First public release.
