# tests

Standard library `unittest`. No runner to install, no dependencies.

```
python3 tests/test_state.py            from research/
python3 -m unittest discover tests
```

Each test builds a fixture research folder in a temp directory, points the tool at it with
`RESEARCH_HOME`, and asserts on the generated `STATE.md` / `entries.csv` or on the `--check`
exit code. Nothing touches a real thread.

What is covered, and why each one matters:

| Group | Guards against |
|---|---|
| `TestStatusResolution` | The table failing to override the entry field, which would make append-only impossible |
| `TestTombstoning` | A superseded claim's evidence leaking into the working context — the failure the whole design exists to prevent |
| `TestDriftDetection` | A resolution claimed in `links` but never recorded, silently closing a blocker |
| `TestParsing` | Commented skeleton placeholders parsing as real entries; multi-line fields truncating; ids allocating wrong |
| `TestConfidenceVocabulary` | Free text in a column meant to be grouped |
| `TestChecker` | Every violation class the validator is supposed to catch, and its exit code |
| `TestDerivation` | `entries.csv` contents, idempotency, line-number accuracy, thread scoping |
| `TestAddAndStatusCommands` | Id allocation, section placement, status rows landing in the status table rather than Stops, and every refused input |
| `TestSchemaValidation` | Every field a reader could group, sort or compute with: id shape, status vocabulary, ISO dates, self-referencing links, pipes widening a markdown table, `days_open` arithmetic |

Several were written after the bug they describe shipped: multi-line fields truncating at the
first newline, skeleton placeholders consuming ids in a fresh deployment, and the whole of
`TestSchemaValidation`, which came out of an adversarial probe run after `confidence` turned
out to be free text the moment it was materialised into a column.

The probe is the method worth repeating on any new field: write the malformed version, run
the tool, and see whether it says anything. Silence is the finding.
