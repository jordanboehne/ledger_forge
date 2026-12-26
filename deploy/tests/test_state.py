#!/usr/bin/env python3
"""Tests for state.py. Standard library only.

    python3 tests/test_state.py          from the research/ folder
    python3 -m unittest discover tests

Each test builds a fixture research folder in a temp directory, points the tool
at it with RESEARCH_HOME, and asserts on the generated STATE.md / entries.csv or
on the --check exit code.
"""
import csv, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, 'state.py')

HEADER = """\
# {name} — research log

**Question:** a question.

**End state:** something checkable.

**Named failure states:** a; b.

**Benchmark:** a known-good sample.

**Categories:** alpha, beta

**Budget:** two passes.

**Status:** active
**Last worked:** 2026-09-14
"""

TABLES = """
## Status changes

| Date | Entry | From | To | Caused by |
|---|---|---|---|---|
{changes}

## Stops

| Date | Trigger | Passes | What was established | Theory | What would unblock |
|---|---|---|---|---|---|
{stops}
"""


def thread(body, changes='', stops='', name='t'):
    return HEADER.format(name=name) + body + TABLES.format(changes=changes, stops=stops)


_FIXTURE_DIRS = []


def tearDownModule():
    """Remove every fixture folder once the module's tests finish. Without this each run
    left one temp folder per fixture in the system temp directory."""
    while _FIXTURE_DIRS:
        shutil.rmtree(_FIXTURE_DIRS.pop(), ignore_errors=True)


class Fixture:
    """A temp research folder with the tool pointed at it. Removed by tearDownModule."""

    def __init__(self, threads):
        self.dir = tempfile.mkdtemp(prefix='ledger-forge-test-')
        _FIXTURE_DIRS.append(self.dir)
        for name, text in threads.items():
            os.makedirs(os.path.join(self.dir, name))
            with open(os.path.join(self.dir, name, 'LOG.md'), 'w') as fh:
                fh.write(text)

    def run(self, *args):
        env = dict(os.environ, RESEARCH_HOME=self.dir)
        return subprocess.run([sys.executable, STATE, *args], env=env,
                              capture_output=True, text=True)

    def state(self):
        self.run()
        return self.read('STATE.md')

    def router(self):
        self.run()
        return self.read('ROUTER.md')

    def read(self, *parts):
        with open(os.path.join(self.dir, *parts)) as fh:
            return fh.read()

    def entries(self):
        self.run()
        with open(os.path.join(self.dir, 'entries.csv')) as fh:
            return {r['id']: r for r in csv.DictReader(fh)}

    def rows(self):
        self.run()
        with open(os.path.join(self.dir, 'entries.csv')) as fh:
            return list(csv.DictReader(fh))


# ---------------------------------------------------------------- status ----

class TestStatusResolution(unittest.TestCase):

    def test_table_overrides_entry_field(self):
        """The entry still says open; the table says resolved. Table wins."""
        f = Fixture({'t': thread(
            "## Blockers\n\n### B-001 — blocked\n- **status:** open\n- **opened:** 2026-09-14\n"
            "- **evidence:** seen.\n- **inference:** theory.\n- **next:** x\n",
            changes='| 2026-09-14 | B-001 | open | resolved | F-009 |')})
        self.assertEqual(f.entries()['B-001']['status'], 'resolved')
        self.assertNotIn('Open blockers', f.state())

    def test_last_row_wins(self):
        f = Fixture({'t': thread(
            "## Blockers\n\n### B-001 — blocked\n- **status:** open\n- **opened:** 2026-09-14\n"
            "- **evidence:** seen.\n- **inference:** theory.\n- **next:** x\n",
            changes=('| 2026-09-14 | B-001 | open | resolved | F-002 |\n'
                     '| 2026-09-15 | B-001 | resolved | open | F-003 |'))})
        self.assertEqual(f.entries()['B-001']['status'], 'open')

    def test_entry_field_is_the_fallback(self):
        f = Fixture({'t': thread(
            "## Blockers\n\n### B-001 — terrain\n- **status:** standing\n- **opened:** 2026-09-14\n"
            "- **evidence:** seen.\n- **inference:** theory.\n- **next:** none\n")})
        s = f.state()
        self.assertIn('Standing constraints', s)
        self.assertEqual(f.entries()['B-001']['status'], 'standing')


# ------------------------------------------------------------ tombstoning ----

class TestTombstoning(unittest.TestCase):

    BODY = ("## Findings\n\n"
            "### F-001 — shallow\n- **status:** open\n- **opened:** 2026-09-14\n- **evidence:** twelve rows.\n"
            "- **inference:** works.\n- **next:** confirm\n\n"
            "### F-002 — fuller\n- **status:** open\n- **opened:** 2026-09-14\n- **evidence:** 104 rows.\n"
            "- **inference:** F-001 saw page one.\n- **links:** supersedes F-001\n"
            "- **next:** none\n")

    def setUp(self):
        self.f = Fixture({'t': thread(
            self.BODY, changes='| 2026-09-14 | F-001 | open | superseded | F-002 |')})
        self.s = self.f.state()

    def test_superseded_entry_loses_its_evidence(self):
        """The whole point: stale claims must not reach an agent's context."""
        self.assertIn('twelve rows', self.f.read('t', 'LOG.md'))
        self.assertNotIn('twelve rows', self.s)

    def test_superseded_entry_is_named_with_its_replacement(self):
        self.assertIn('| F-001 | superseded | F-002 |', self.s)

    def test_current_finding_keeps_full_detail(self):
        self.assertIn('104 rows', self.s)
        self.assertIn('supersedes F-001', self.s)


# ----------------------------------------------------------------- drift ----

class TestDriftDetection(unittest.TestCase):

    BODY = ("## Findings\n\n### F-001 — claims a close\n- **status:** open\n- **opened:** 2026-09-14\n"
            "- **evidence:** seen.\n- **inference:** theory.\n- **confidence:** high\n"
            "- **links:** resolves B-001\n- **next:** none\n\n"
            "## Blockers\n\n### B-001 — contested\n- **status:** open\n- **opened:** 2026-09-14\n"
            "- **evidence:** seen.\n- **inference:** theory.\n- **confidence:** low\n"
            "- **next:** x\n")

    def test_claim_without_status_row_is_flagged(self):
        f = Fixture({'t': thread(self.BODY)})
        self.assertIn('F-001 claims to resolve this, but no status row', f.state())
        self.assertEqual(f.run('--check').returncode, 1)

    def test_claim_with_status_row_is_clean(self):
        f = Fixture({'t': thread(
            self.BODY, changes='| 2026-09-14 | B-001 | open | resolved | F-001 |')})
        self.assertNotIn('claims to resolve', f.state())
        self.assertEqual(f.run('--check').returncode, 0, f.run('--check').stdout)


# --------------------------------------------------------------- parsing ----

class TestParsing(unittest.TestCase):

    def test_commented_entries_are_inert(self):
        """The skeleton ships placeholders inside HTML comments; they must not
        parse, or a fresh thread starts with phantom entries and burnt ids."""
        f = Fixture({'t': thread(
            "## Findings\n\n<!--\n\n### F-001 — placeholder\n- **status:** open\n- **opened:** 2026-09-14\n"
            "- **evidence:** nothing.\n- **next:** none\n\n-->\n")})
        self.assertEqual(f.entries(), {})
        self.assertIn('next free ids:** F-001', f.state())

    def test_multiline_fields_are_joined(self):
        f = Fixture({'t': thread(
            "## Findings\n\n### F-001 — wrapped\n- **status:** open\n- **opened:** 2026-09-14\n"
            "- **evidence:** first line\n  second line\n  third line.\n"
            "- **inference:** theory.\n- **next:** x\n")})
        self.assertIn('first line second line third line.', f.state())

    def test_next_free_id_is_per_prefix(self):
        f = Fixture({'t': thread(
            "## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n- **evidence:** x.\n"
            "- **inference:** y.\n- **next:** z\n\n"
            "### F-007 — b\n- **status:** open\n- **opened:** 2026-09-14\n- **evidence:** x.\n"
            "- **inference:** y.\n- **next:** z\n\n"
            "## Blockers\n\n### B-003 — c\n- **status:** open\n- **opened:** 2026-09-14\n- **evidence:** x.\n"
            "- **inference:** y.\n- **next:** z\n")})
        self.assertIn('F-008, B-004, Q-001', f.state())


class TestConfidenceVocabulary(unittest.TestCase):
    """Free text in a column you want to group by is a data-quality failure."""

    def entry(self, conf):
        return Fixture({'t': thread(
            f"## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
            f"- **evidence:** x.\n- **inference:** y.\n- **confidence:** {conf}\n"
            f"- **next:** z\n")})

    def test_bare_term_is_kept(self):
        self.assertEqual(self.entry('high').entries()['F-001']['confidence'], 'high')

    def test_qualifier_is_split_into_a_note(self):
        row = self.entry('medium — the sequence is inferred').entries()['F-001']
        self.assertEqual(row['confidence'], 'medium')
        self.assertEqual(row['confidence_note'], 'the sequence is inferred')

    def test_the_note_survives_into_state(self):
        self.assertIn('confidence medium (the sequence is inferred)',
                      self.entry('medium — the sequence is inferred').state())

    def test_note_survives_into_entries_csv(self):
        row = self.entry('low - only one probe').entries()['F-001']
        self.assertEqual((row['confidence'], row['confidence_note']),
                         ('low', 'only one probe'))

    def test_unrecognised_confidence_fails_check(self):
        f = self.entry('fairly sure'); f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('confidence must start with', r.stdout)

    def test_missing_confidence_fails_check(self):
        f = Fixture({'t': thread("## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
                                 "- **evidence:** x.\n- **inference:** y.\n- **next:** z\n")})
        f.run()
        self.assertIn('(missing)', f.run('--check').stdout)


# --------------------------------------------------------------- checker ----

class TestChecker(unittest.TestCase):

    def check(self, **kw):
        f = Fixture({'t': thread(**kw)})
        f.run()                      # --check requires a current STATE.md
        return f.run('--check')

    def test_clean_thread_passes(self):
        r = self.check(body="## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
                            "- **evidence:** x.\n- **inference:** y.\n"
                            "- **confidence:** high\n- **next:** z\n")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_blocker_without_theory_fails(self):
        r = self.check(body="## Blockers\n\n### B-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
                            "- **evidence:** x.\n- **next:** z\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn('no theory', r.stdout)

    def test_open_entry_without_next_step_fails(self):
        r = self.check(body="## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
                            "- **evidence:** x.\n- **inference:** y.\n")
        self.assertIn('no next step', r.stdout)

    def test_finding_without_evidence_fails(self):
        r = self.check(body="## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
                            "- **inference:** y.\n- **next:** z\n")
        self.assertIn('no evidence', r.stdout)

    def test_duplicate_id_fails(self):
        r = self.check(body="## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
                            "- **evidence:** x.\n- **inference:** y.\n- **next:** z\n\n"
                            "### F-001 — b\n- **status:** open\n- **opened:** 2026-09-14\n- **evidence:** x.\n"
                            "- **inference:** y.\n- **next:** z\n")
        self.assertIn('duplicate id F-001', r.stdout)

    def test_status_row_for_unknown_entry_fails(self):
        r = self.check(body="## Findings\n", changes='| 2026-09-14 | B-099 | open | resolved | F-404 |')
        self.assertIn('names B-099', r.stdout)
        self.assertIn('caused by F-404', r.stdout)

    def test_unfilled_header_fails(self):
        f = Fixture({'t': '# t\n\n**Question:** <the one sentence>\n\n'
                          '**End state:** ok.\n\n**Named failure states:** a.\n\n'
                          '**Budget:** two.\n\n**Status:** active\n'})
        f.run()
        r = f.run('--check')
        self.assertIn('"question" is missing or unfilled', r.stdout)

    def test_stale_state_file_fails(self):
        f = Fixture({'t': thread("## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
                                 "- **evidence:** x.\n- **inference:** y.\n- **next:** z\n")})
        f.run()
        with open(os.path.join(f.dir, 't', 'LOG.md'), 'a') as fh:
            fh.write("\n### F-002 — b\n- **status:** open\n- **opened:** 2026-09-14\n- **evidence:** x.\n"
                     "- **inference:** y.\n- **next:** z\n")
        self.assertEqual(f.run('--check').returncode, 1)
        self.assertIn('stale', f.run('--check').stdout)

    def test_regenerating_on_a_later_day_is_not_stale(self):
        """The generated-on line must not make a clean tree fail tomorrow."""
        f = Fixture({'t': thread("## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
                                 "- **evidence:** x.\n- **inference:** y.\n"
                                 "- **confidence:** high\n- **next:** z\n")})
        f.run()
        text = f.read('STATE.md').replace('Generated 2', 'Generated 1')  # older date
        with open(os.path.join(f.dir, 'STATE.md'), 'w') as fh:
            fh.write(text)
        self.assertEqual(f.run('--check').returncode, 0, f.run('--check').stdout)


# ------------------------------------------------------------ derivation ----

class TestDerivation(unittest.TestCase):

    BODY = ("## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
            "- **evidence:** x.\n- **inference:** y.\n- **confidence:** high\n"
            "- **links:** resolves B-001\n- **next:** z\n\n"
            "## Blockers\n\n### B-001 — b\n- **status:** open\n- **opened:** 2026-09-14\n- **evidence:** x.\n"
            "- **inference:** y.\n- **next:** z\n")

    def test_entries_csv_materialises_every_entry(self):
        f = Fixture({'t': thread(
            self.BODY, changes='| 2026-09-14 | B-001 | open | resolved | F-001 |')})
        rows = f.entries()
        self.assertEqual(set(rows), {'F-001', 'B-001'})
        self.assertEqual(rows['F-001']['kind'], 'finding')
        self.assertEqual(rows['F-001']['confidence'], 'high')
        self.assertEqual(rows['F-001']['acts'], 'resolves:B-001')
        self.assertEqual(rows['B-001']['caused_by'], 'F-001')
        self.assertEqual(rows['B-001']['changed'], '2026-09-14')
        self.assertEqual(rows['B-001']['thread'], 't')

    def test_output_is_idempotent(self):
        f = Fixture({'t': thread(self.BODY)})
        self.assertEqual(f.state(), f.state())

    def test_line_numbers_point_at_the_entry_heading(self):
        f = Fixture({'t': thread(self.BODY)})
        line = int(f.entries()['B-001']['line'])
        log = f.read('t', 'LOG.md').splitlines()
        self.assertTrue(log[line - 1].startswith('### B-001'))

    def test_threads_are_scoped_separately(self):
        f = Fixture({'t': thread(self.BODY, name='t'),
                     'u': thread(self.BODY, name='u')})
        rows = f.rows()
        self.assertEqual(len([r for r in rows if r['thread'] == 'u']), 2)
        self.assertEqual(f.state().count('**Source:**'), 2)


class TestHeaderAndSections(unittest.TestCase):
    """Header completeness and the presence of the tables the scheme depends on."""

    ENTRY = ("## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
             "- **evidence:** x.\n- **inference:** y.\n- **confidence:** high\n- **next:** z\n")

    def test_missing_benchmark_fails(self):
        text = thread(self.ENTRY).replace('**Benchmark:** a known-good sample.\n\n', '')
        f = Fixture({'t': text}); f.run()
        self.assertIn('"benchmark" is missing or unfilled', f.run('--check').stdout)

    def test_missing_status_changes_table_fails(self):
        """A log with nowhere to record status silently freezes every entry."""
        head = thread(self.ENTRY).split('## Status changes')[0]
        f = Fixture({'t': head}); f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('status cannot be recorded', r.stdout)

    def test_header_order_matches_the_skeleton(self):
        f = Fixture({'t': thread(self.ENTRY)})
        labels = [l.split(':')[0] for l in f.state().splitlines()
                  if l.startswith('**') and l.split(':')[0].strip('*') in
                  ('Question', 'End state', 'Named failure states', 'Benchmark', 'Budget')]
        self.assertEqual(labels, ['**Question', '**End state', '**Named failure states',
                                  '**Benchmark', '**Budget'])


class TestSettledStatus(unittest.TestCase):
    """A finding that needs no further action must have somewhere to go that does
    not claim it was verified. That tier is `settled`; `established` is stricter and
    has to be earned (see TestTrustTiers)."""

    E = ("## Findings\n\n### F-001 — a\n- **status:** open\n- **opened:** 2026-09-14\n"
         "- **evidence:** x.\n- **inference:** y.\n- **confidence:** high\n")

    def test_settled_finding_needs_no_next_step(self):
        f = Fixture({'t': thread(
            self.E, changes='| 2026-09-14 | F-001 | open | provisional | — |')})
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_open_finding_still_needs_a_next_step(self):
        f = Fixture({'t': thread(self.E)}); f.run()
        self.assertIn('no next step', f.run('--check').stdout)

    def test_settled_finding_stays_in_current_findings(self):
        f = Fixture({'t': thread(
            self.E, changes='| 2026-09-14 | F-001 | open | provisional | — |')})
        s = f.state()
        self.assertIn('Current findings', s)
        self.assertNotIn('| F-001 |', s)          # not tombstoned
        self.assertEqual(f.entries()['F-001']['status'], 'provisional')


class TestOverturningASettledFinding(unittest.TestCase):
    """No status is terminal. A settled finding must still be overturnable by new
    evidence years later, and the overturned version must leave the context.

    These tests exist because the behaviour is currently emergent — `established`
    is in LIVE and status is last-row-wins — rather than explicitly implemented.
    An edit could make it terminal without any other test noticing."""

    BODY = ("## Findings\n\n"
            "### F-001 — settled long ago, and wrong\n- **status:** open\n"
            "- **opened:** 2026-01-10\n- **evidence:** the endpoint returned 12 rows.\n"
            "- **inference:** the endpoint is complete.\n- **confidence:** high\n\n"
            "### F-002 — new evidence overturns it\n- **status:** open\n"
            "- **opened:** 2026-09-14\n- **evidence:** 104 rows across 9 pages.\n"
            "- **inference:** F-001 measured one page.\n- **confidence:** high\n"
            "- **links:** refutes F-001\n- **next:** none\n")
    SETTLE = '| 2026-02-01 | F-001 | open | provisional | — |'
    OVERTURN = '| 2026-09-14 | F-001 | provisional | withdrawn | F-002 |'

    def built(self, *rows):
        f = Fixture({'t': thread(self.BODY, changes='\n'.join(rows))})
        f.run()
        return f

    def test_a_settled_finding_can_be_overturned_years_later(self):
        f = self.built(self.SETTLE, self.OVERTURN)
        self.assertEqual(f.entries()['F-001']['status'], 'withdrawn')
        self.assertEqual(f.entries()['F-001']['caused_by'], 'F-002')
        self.assertEqual(f.run('--check').returncode, 0)

    def test_the_overturned_claim_leaves_the_working_context(self):
        state = self.built(self.SETTLE, self.OVERTURN).state()
        self.assertNotIn('the endpoint is complete', state)
        self.assertNotIn('returned 12 rows', state)
        self.assertIn('| F-001 | withdrawn | F-002 |', state)

    def test_lifetime_spans_the_whole_history_not_just_the_settled_period(self):
        self.assertEqual(self.built(self.SETTLE, self.OVERTURN)
                         .entries()['F-001']['days_open'], '247')

    def test_drift_detection_still_guards_a_settled_finding(self):
        """Claiming to refute a settled finding without recording it must
        still be caught — otherwise settling a finding would disable the guard."""
        f = self.built(self.SETTLE)
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('F-002 claims to refute this, but no status row', r.stdout)

    def test_a_settled_finding_can_also_be_reopened(self):
        f = self.built(self.SETTLE, '| 2026-09-14 | F-001 | provisional | open | F-002 |')
        self.assertEqual(f.entries()['F-001']['status'], 'open')


class TestAddAndStatusCommands(unittest.TestCase):
    """--add and --status make logging-as-you-go cheap. If they are wrong, entries
    land in the wrong section or ids collide, which is worse than not having them."""

    HEAD = ("# t — research log\n\n**Question:** q.\n\n**End state:** e.\n\n"
            "**Named failure states:** a.\n\n**Benchmark:** none.\n\n**Budget:** two.\n\n"
            "**Status:** active\n**Last worked:** 2026-09-14\n\n---\n\n"
            "## Findings\n\n---\n\n## Blockers\n\n---\n\n## Questions\n\n---\n\n"
            "## Status changes\n\n| Date | Entry | From | To | Caused by |\n"
            "|---|---|---|---|---|\n\n---\n\n## Stops\n\n"
            "| Date | Trigger | Passes | What was established | Theory | What would unblock |\n"
            "|---|---|---|---|---|---|\n")

    def setUp(self):
        self.f = Fixture({'t': self.HEAD})

    def add(self, *args):
        if '--category' not in args:
            args += ('--category', 'alpha')
        return self.f.run('--add', 't', *args).stdout.strip().split('\n')[0]

    def test_allocates_the_next_id_per_prefix(self):
        self.assertEqual(self.add('F', '--title', 'a', '--evidence', 'x',
                                  '--inference', 'y', '--confidence', 'high',
                                  '--next', 'z'), 'F-001')
        self.assertEqual(self.add('B', '--title', 'b', '--evidence', 'x',
                                  '--inference', 'y', '--confidence', 'low',
                                  '--next', 'z'), 'B-001')
        self.assertEqual(self.add('F', '--title', 'c', '--evidence', 'x',
                                  '--inference', 'y', '--confidence', 'high',
                                  '--next', 'z'), 'F-002')

    def test_entries_land_in_their_own_section(self):
        self.add('B', '--title', 'b', '--evidence', 'x', '--inference', 'y',
                 '--confidence', 'low', '--next', 'z')
        log = self.f.read('t', 'LOG.md')
        blockers = log.index('## Blockers')
        self.assertGreater(log.index('### B-001'), blockers)
        self.assertLess(log.index('### B-001'), log.index('## Questions'))

    def test_added_entries_validate(self):
        self.add('F', '--title', 'a', '--evidence', 'x', '--inference', 'y',
                 '--confidence', 'high', '--next', 'z', '--category', 'alpha')
        self.f.run()
        r = self.f.run('--check')
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_status_row_lands_in_the_status_table_not_stops(self):
        self.add('B', '--title', 'b', '--evidence', 'x', '--inference', 'y',
                 '--confidence', 'low', '--next', 'z')
        self.add('F', '--title', 'a', '--evidence', 'x', '--inference', 'y',
                 '--confidence', 'high', '--links', 'resolves B-001', '--next', 'z')
        self.f.run('--status', 't', 'B-001', 'resolved', '--cause', 'F-001')
        log = self.f.read('t', 'LOG.md')
        import datetime as _dt
        row = f'| {_dt.date.today().isoformat()} | B-001 | open | resolved | F-001 |'
        self.assertIn(row, log)
        self.assertLess(log.index(row), log.index('## Stops'))
        self.assertEqual(self.f.entries()['B-001']['status'], 'resolved')

    def test_status_reads_the_current_status_as_the_from_value(self):
        self.add('F', '--title', 'a', '--evidence', 'x', '--inference', 'y',
                 '--confidence', 'high', '--next', 'z')
        self.f.run('--status', 't', 'F-001', 'load-bearing')
        self.f.run('--status', 't', 'F-001', 'superseded')
        self.assertIn('| F-001 | load-bearing | superseded |', self.f.read('t', 'LOG.md'))

    def test_bad_input_is_refused(self):
        for args, msg in [
            (('--add', 't', 'X', '--title', 'z'), 'kind must be one of'),
            (('--status', 't', 'B-099', 'resolved'), 'no entry B-099'),
            (('--add', 'nosuch', 'F', '--title', 'z'), 'no such thread'),
        ]:
            r = self.f.run(*args)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(msg, r.stdout + r.stderr)

    def test_unknown_status_value_is_refused(self):
        self.add('F', '--title', 'a', '--evidence', 'x', '--inference', 'y',
                 '--confidence', 'high', '--next', 'z')
        r = self.f.run('--status', 't', 'F-001', 'banana')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('to must be one of', r.stdout + r.stderr)


class TestTrustTiers(unittest.TestCase):
    """Nothing is promoted by agreement. A claim rises only by surviving genuine
    attempts to break it, or by resting on an external document of record."""

    F = ("### F-001 — base fact\n- **status:** open\n- **opened:** 2026-09-15\n"
         "- **evidence:** the source states 100 and 50.\n"
         "- **inference:** it constrains everything downstream.\n"
         "- **confidence:** high\n- **next:** none\n")

    def C(self, n, ctype, outcome='held', target='F-001'):
        return (f"### C-{n:03d} — attempt {n}\n- **status:** open\n"
                f"- **opened:** 2026-09-15\n- **type:** {ctype}\n- **target:** {target}\n"
                f"- **would falsify:** a figure disagreeing with the claim\n"
                f"- **tried:** what was attempted\n- **found:** what it turned up\n"
                f"- **outcome:** {outcome}\n")

    def built(self, status, *challenges, extra=''):
        body = '## Findings\n\n' + self.F + extra
        if challenges:
            body += '\n## Challenges\n\n' + '\n'.join(challenges)
        f = Fixture({'t': thread(
            body, changes=f'| 2026-09-15 | F-001 | open | {status} | — |')})
        f.run()
        return f, f.run('--check')

    # --- provisional is the default and claims nothing ----------------------
    def test_provisional_needs_nothing_and_asserts_nothing(self):
        _, r = self.built('provisional')
        self.assertEqual(r.returncode, 0, r.stdout)

    # --- unfalsified needs a survived attempt, and a grounded one -----------
    def test_unfalsified_with_no_attempt_fails(self):
        _, r = self.built('unfalsified')
        self.assertIn('needs a falsification attempt', r.stdout)

    def test_unfalsified_on_an_intrinsic_attempt_alone_fails(self):
        """The model arguing with itself is not an external check."""
        _, r = self.built('unfalsified', self.C(1, 'scope'))
        self.assertIn('needs at least one GROUNDED attempt', r.stdout)

    def test_unfalsified_on_a_grounded_attempt_passes(self):
        _, r = self.built('unfalsified', self.C(1, 'recompute'))
        self.assertEqual(r.returncode, 0, r.stdout)

    # --- load-bearing needs two distinct, one grounded ----------------------
    def test_load_bearing_with_one_attempt_fails(self):
        _, r = self.built('load-bearing', self.C(1, 'recompute'))
        self.assertIn('two surviving attempts of DIFFERENT types', r.stdout)

    def test_two_attempts_of_the_same_means_do_not_count(self):
        _, r = self.built('load-bearing', self.C(1, 'recompute'), self.C(2, 'recompute'))
        self.assertIn('1 distinct type', r.stdout)

    def test_two_intrinsic_attempts_do_not_promote(self):
        _, r = self.built('load-bearing', self.C(1, 'scope'), self.C(2, 'alternative'))
        self.assertIn('at least one of them grounded', r.stdout)

    def test_one_grounded_plus_one_intrinsic_promotes(self):
        _, r = self.built('load-bearing', self.C(1, 'recompute'), self.C(2, 'scope'))
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_two_grounded_of_different_means_promote(self):
        _, r = self.built('load-bearing', self.C(1, 'primary'), self.C(2, 'currency'))
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_an_attempt_that_did_not_survive_does_not_count(self):
        _, r = self.built('load-bearing', self.C(1, 'recompute'),
                          self.C(2, 'primary', outcome='inconclusive'))
        self.assertIn('1 survived', r.stdout)

    # --- test power: an attempt that could not have failed proves nothing ---
    def test_an_attempt_with_no_falsification_condition_is_refused(self):
        weak = ("### C-001 — thin\n- **status:** open\n- **opened:** 2026-09-15\n"
                "- **type:** primary\n- **target:** F-001\n- **tried:** looked again\n"
                "- **found:** still says so\n- **outcome:** held\n")
        _, r = self.built('provisional', weak)
        self.assertIn('no "would falsify"', r.stdout)
        self.assertIn('has no power', r.stdout)

    # --- attestation is a separate route, not a reasoning chain -------------
    def test_attested_without_a_document_is_refused(self):
        _, r = self.built('attested')
        self.assertIn('needs an "attestation" field', r.stdout)

    def test_attested_with_a_document_needs_no_attempts(self):
        F = self.F.replace('- **next:** none\n',
                           '- **attestation:** supplier batch code sheet, lot 4471\n'
                           '- **next:** none\n')
        f = Fixture({'t': thread('## Findings\n\n' + F,
                                 changes='| 2026-09-15 | F-001 | open | attested | — |')})
        f.run()
        self.assertEqual(f.run('--check').returncode, 0, f.run('--check').stdout)

    # --- falsified targets must move ---------------------------------------
    def test_a_falsified_target_must_be_moved_out_of_the_live_set(self):
        _, r = self.built('provisional', self.C(1, 'primary', outcome='broke'))
        self.assertIn('broke F-001', r.stdout)
        self.assertIn('supersede or withdraw', r.stdout)

    def test_outcomes_render_as_what_happened_to_the_target(self):
        f, _ = self.built('provisional', self.C(1, 'scope', outcome='broke'),
                          self.C(2, 'primary', outcome='held'))
        s = f.state()
        self.assertIn('falsified', s)
        self.assertIn('survived', s)
        self.assertIn('never to the attempt', s)

    def test_grounding_is_shown_per_attempt(self):
        f, _ = self.built('provisional', self.C(1, 'scope'), self.C(2, 'primary'))
        s = f.state()
        self.assertIn('| scope | no |', s)
        self.assertIn('| primary | yes |', s)

    def test_attempt_needs_type_outcome_tried_and_found(self):
        bad = ("### C-001 — thin\n- **status:** open\n- **opened:** 2026-09-15\n"
               "- **type:** vibes\n- **target:** F-001\n- **outcome:** maybe\n")
        _, r = self.built('provisional', bad)
        for expect in ('type must be one of', 'outcome must be one of',
                       'no "tried"', 'no "found"'):
            self.assertIn(expect, r.stdout)

    def test_an_attempt_pointing_at_nothing_is_caught(self):
        orphan = ("### C-001 — attacks a ghost\n- **status:** open\n"
                  "- **opened:** 2026-09-15\n- **type:** scope\n- **target:** F-404\n"
                  "- **would falsify:** anything\n- **tried:** something\n"
                  "- **found:** something\n- **outcome:** held\n")
        _, r = self.built('provisional', orphan)
        self.assertEqual(r.returncode, 1)
        self.assertIn('target F-404 does not exist', r.stdout)


class TestLoadBearingAndDerivedNumbers(unittest.TestCase):
    """Advisory notes. They never fail the build - they aim scrutiny."""

    def build(self, *bodies):
        f = Fixture({'t': thread('## Findings\n\n' + '\n'.join(bodies))})
        return f

    def entry(self, n, evidence, inference):
        return (f"### F-{n:03d} — entry {n}\n- **status:** open\n"
                f"- **opened:** 2026-09-14\n- **evidence:** {evidence}\n"
                f"- **inference:** {inference}\n- **confidence:** high\n- **next:** z\n")

    def test_dependents_are_counted_from_citations(self):
        f = self.build(self.entry(1, 'a', 'b'),
                       self.entry(2, 'a', 'follows from F-001'),
                       self.entry(3, 'a', 'also rests on F-001'))
        self.assertEqual(f.entries()['F-001']['load'], '2')
        self.assertEqual(f.entries()['F-002']['load'], '0')

    def test_load_bearing_but_unpromoted_is_flagged(self):
        f = self.build(self.entry(1, 'a', 'b'),
                       self.entry(2, 'a', 'from F-001'),
                       self.entry(3, 'a', 'from F-001'))
        self.assertIn('2 entries depend on this', f.entries()['F-001']['notes'])
        self.assertIn('Depended on but never attacked', f.state())

    def test_notes_do_not_fail_the_check(self):
        f = self.build(self.entry(1, 'a', 'b'), self.entry(2, 'a', 'from F-001'),
                       self.entry(3, 'a', 'from F-001'))
        f.run()
        self.assertEqual(f.run('--check').returncode, 0)

    def test_a_number_only_in_the_inference_is_flagged(self):
        f = self.build(self.entry(1, 'the source states 100 and 50', 'the total is 204'))
        self.assertIn('204', f.entries()['F-001']['notes'])

    def test_a_number_the_evidence_states_is_not_flagged(self):
        f = self.build(self.entry(1, 'the source states 204', 'the total of 204 holds'))
        self.assertNotIn('computed, not observed', f.entries()['F-001']['notes'])

    def test_digits_glued_to_letters_are_names_not_quantities(self):
        f = self.build(self.entry(1, 'the API is described', 'Win32 and x86 are named here'))
        self.assertNotIn('computed, not observed', f.entries()['F-001']['notes'])

    def test_entry_ids_are_not_read_as_numbers(self):
        f = self.build(self.entry(1, 'a', 'b'), self.entry(2, 'a', 'given F-001 it holds'))
        self.assertNotIn('computed, not observed', f.entries()['F-002']['notes'])


class TestEarnedButUnpromoted(unittest.TestCase):
    """The other half of the promotion rule. The checker refuses a tier that was
    not earned; it must also say when one was earned and never taken. Without
    this, a project ran three days with its only qualifying finding unpromoted
    and nothing pointed at it. See D-012."""

    F = TestTrustTiers.F
    C = TestTrustTiers.C

    def built(self, status, *challenges):
        body = '## Findings\n\n' + self.F
        if challenges:
            body += '\n## Challenges\n\n' + '\n'.join(challenges)
        f = Fixture({'t': thread(
            body, changes=f'| 2026-09-15 | F-001 | open | {status} | - |')})
        f.run()
        return f

    def note(self, f):
        return f.entries()['F-001']['notes']

    def test_provisional_with_a_grounded_survivor_is_flagged(self):
        f = self.built('provisional', self.C(1, 'recompute'))
        self.assertIn('has earned unfalsified', self.note(f))

    def test_provisional_with_two_distinct_one_grounded_names_the_top_tier(self):
        f = self.built('provisional', self.C(1, 'recompute'), self.C(2, 'scope'))
        self.assertIn('has earned load-bearing', self.note(f))
        self.assertNotIn('has earned unfalsified', self.note(f))

    def test_unfalsified_that_has_earned_load_bearing_is_flagged(self):
        f = self.built('unfalsified', self.C(1, 'recompute'), self.C(2, 'scope'))
        self.assertIn('has earned load-bearing', self.note(f))

    def test_a_finding_already_at_the_earned_tier_is_silent(self):
        f = self.built('unfalsified', self.C(1, 'recompute'))
        self.assertNotIn('has earned', self.note(f))

    def test_an_intrinsic_survivor_alone_earns_nothing(self):
        f = self.built('provisional', self.C(1, 'scope'))
        self.assertNotIn('has earned', self.note(f))

    def test_a_broken_attempt_earns_nothing(self):
        f = self.built('provisional', self.C(1, 'recompute', outcome='broke'))
        self.assertNotIn('has earned', self.note(f))

    def test_the_note_never_fails_the_check(self):
        f = self.built('provisional', self.C(1, 'recompute'))
        self.assertEqual(f.run('--check').returncode, 0)

    def test_check_surfaces_it_as_an_advisory(self):
        f = self.built('provisional', self.C(1, 'recompute'))
        r = f.run('--check')
        self.assertIn('NOTE', r.stdout)
        self.assertIn('has earned unfalsified', r.stdout)
        self.assertIn('earned a tier they were never given', r.stdout)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_check_is_silent_when_nothing_is_owed(self):
        f = self.built('unfalsified', self.C(1, 'recompute'))
        r = f.run('--check')
        self.assertNotIn('has earned', r.stdout)
        self.assertNotIn('earned a tier', r.stdout)

    def test_the_note_says_how_to_act_on_it(self):
        f = self.built('provisional', self.C(1, 'recompute'))
        self.assertIn('status row', self.note(f))

    def test_a_blocker_is_never_told_it_earned_a_tier(self):
        """Trust tiers apply to claims, not obstacles - B-012 standing."""
        body = ('## Blockers\n\n### B-001 - an obstacle\n- **status:** open\n'
                '- **opened:** 2026-09-15\n- **evidence:** it blocks.\n'
                '- **inference:** so work stops.\n- **confidence:** high\n'
                '- **next:** z\n'
                '\n## Challenges\n\n' + self.C(1, 'recompute', target='B-001'))
        f = Fixture({'t': thread(body)})
        f.run()
        self.assertNotIn('has earned', f.entries()['B-001']['notes'])


class TestRouter(unittest.TestCase):
    """ROUTER.md is the map: every entry as one addressable line. It exists
    because STATE.md outgrew a single read, and it
    is generated from the same parse so the two cannot disagree."""

    def entry(self, n, kind='F', status='open', title='a thing', inference='b'):
        return (f"### {kind}-{n:03d} — {title}\n- **status:** {status}\n"
                f"- **opened:** 2026-09-14\n- **evidence:** a source says so.\n"
                f"- **inference:** {inference}\n- **confidence:** high\n"
                f"- **next:** none\n")

    def build(self, body, changes=''):
        f = Fixture({'t': thread(body, changes=changes)})
        f.run()
        return f

    def test_an_entry_is_one_row_carrying_its_line_number(self):
        f = self.build('## Findings\n\n' + self.entry(1))
        line = f.entries()['F-001']['line']
        row = [l for l in f.router().splitlines() if '`F-001`' in l]
        row = [l for l in row if l.startswith('|')]
        self.assertEqual(len(row), 1, row)
        self.assertIn(f'| {line} |', row[0])
        self.assertIn('a thing', row[0])

    def test_relationships_run_both_ways(self):
        f = self.build('## Findings\n\n' + self.entry(1)
                       + self.entry(2, inference='this follows from F-001'))
        r = {l.split('|')[1].strip(): l for l in f.router().splitlines()
             if l.startswith('| `F-')}
        self.assertIn('F-002', r['`F-001`'].split('|')[8])   # holds up
        self.assertIn('F-001', r['`F-002`'].split('|')[7])   # rests on

    def test_a_superseded_finding_is_a_tombstone_not_a_live_row(self):
        f = self.build('## Findings\n\n' + self.entry(1) + self.entry(2),
                       changes='| 2026-09-15 | F-001 | open | superseded | F-002 |')
        text = f.router()
        head, closed = text.split('## Closed')
        self.assertNotIn('`F-001`', head)
        self.assertIn('`F-001`', closed)
        self.assertIn('superseded', closed)

    def test_blockers_are_ordered_by_what_rests_on_them(self):
        body = ('## Blockers\n\n' + self.entry(1, 'B') + self.entry(2, 'B')
                + '\n## Findings\n\n' + self.entry(1, inference='needs B-002')
                + self.entry(2, inference='also needs B-002'))
        f = self.build(body)
        q = f.router().split('## Open blockers')[1]
        self.assertLess(q.index('`B-002`'), q.index('`B-001`'))

    def test_it_says_a_row_is_not_evidence(self):
        f = self.build('## Findings\n\n' + self.entry(1))
        self.assertIn('not evidence', f.router())

    def test_a_stale_router_fails_the_check_like_a_stale_state(self):
        f = self.build('## Findings\n\n' + self.entry(1))
        with open(os.path.join(f.dir, 'ROUTER.md'), 'a') as fh:
            fh.write('\nhand-edited\n')
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('ROUTER.md is stale', r.stdout)

    def test_a_missing_router_fails_the_check(self):
        f = self.build('## Findings\n\n' + self.entry(1))
        os.remove(os.path.join(f.dir, 'ROUTER.md'))
        self.assertIn('ROUTER.md is stale or missing', f.run('--check').stdout)

    def test_challenges_and_bugfixes_are_not_routed(self):
        """They are the record of an attempt, not something to act on."""
        body = ('## Findings\n\n' + self.entry(1) + '\n## Challenges\n\n'
                + "### C-001 — an attempt\n- **status:** open\n"
                "- **opened:** 2026-09-15\n- **type:** recompute\n- **target:** F-001\n"
                "- **would falsify:** a different total\n- **tried:** adding\n"
                "- **found:** the same\n- **outcome:** held\n")
        f = self.build(body)
        self.assertNotIn('`C-001`', f.router())

    def test_advisories_reach_the_map(self):
        body = ('## Findings\n\n' + self.entry(1)
                + self.entry(2, inference='rests on F-001')
                + self.entry(3, inference='also rests on F-001'))
        f = self.build(body)
        self.assertIn('## Advisories', f.router())
        self.assertIn('2 entries depend on this', f.router())

    def test_it_stays_small_enough_to_read(self):
        """The whole point. If the map needs chunking, it is not a map."""
        body = '## Findings\n\n' + ''.join(
            self.entry(n, title='a finding with a reasonably long heading of its own')
            for n in range(1, 201))
        f = self.build(body)
        self.assertLess(len(f.router()), 60000, len(f.router()))


class TestSchemaValidation(unittest.TestCase):
    """Every field a reader could group, sort or compute with must be constrained.
    Each of these shipped silently accepted until an adversarial probe found it."""

    E = ("## Findings\n\n### {id} — {t}\n- **status:** {s}\n- **opened:** {d}\n"
         "- **evidence:** x.\n- **inference:** y.\n- **confidence:** high\n"
         "- **links:** {l}\n- **next:** z\n")

    def probe(self, id='F-001', t='a', s='open', d='2026-09-14', l='', changes=''):
        f = Fixture({'t': thread(self.E.format(id=id, t=t, s=s, d=d, l=l),
                                 changes=changes)})
        f.run()
        return f, f.run('--check')

    def test_sloppy_date_fails(self):
        self.assertIn('opened must be YYYY-MM-DD', self.probe(d='2026-9-4')[1].stdout)

    def test_prose_date_fails(self):
        self.assertIn('opened must be YYYY-MM-DD', self.probe(d='Sept 14')[1].stdout)

    def test_missing_date_fails(self):
        self.assertIn('no opened date', self.probe(d='')[1].stdout)

    def test_bad_date_in_status_row_fails(self):
        _, r = self.probe(changes='| whenever | F-001 | open | resolved | F-002 |')
        self.assertIn('is not YYYY-MM-DD', r.stdout)

    def test_invented_status_fails(self):
        _, r = self.probe(s='banana')
        self.assertIn('status must be one of', r.stdout)

    def test_invented_status_in_table_fails(self):
        _, r = self.probe(changes='| 2026-09-14 | F-001 | open | banana | F-002 |')
        self.assertIn("sets 'banana'", r.stdout)

    def test_malformed_id_fails(self):
        self.assertIn('id must look like F-001', self.probe(id='F-1')[1].stdout)

    def test_entry_causing_its_own_change_fails(self):
        _, r = self.probe(changes='| 2026-09-14 | F-001 | open | resolved | F-001 |')
        self.assertIn('causing its own status change', r.stdout)

    def test_entry_acting_on_itself_fails(self):
        self.assertIn('supersedes itself',
                      self.probe(l='supersedes F-001')[1].stdout)

    def test_pipe_in_title_does_not_add_table_columns(self):
        """A pipe in a tombstoned title would silently widen the markdown table."""
        f, _ = self.probe(t='a | b | c',
                          changes='| 2026-09-14 | F-001 | open | superseded | F-002 |')
        row = [l for l in f.state().splitlines()
               if l.startswith('| F-001 |')][0]
        cells = re.split(r'(?<!\\)\|', row.strip('|'))
        self.assertEqual(len(cells), 5, row)

    def test_days_open_is_computed(self):
        f, _ = self.probe(changes='| 2026-09-24 | F-001 | open | resolved | F-002 |')
        self.assertEqual(f.entries()['F-001']['days_open'], '10')

    def test_days_open_is_blank_when_the_date_is_unusable(self):
        f, _ = self.probe(d='whenever')
        self.assertEqual(f.entries()['F-001']['days_open'], '')



BUG = """
## Bugs

### D-001 — a thing misbehaves
- **status:** {dstatus}
- **opened:** 2026-09-14
- **symptom:** it returned 3 where 4 was expected.
- **cause:** an off-by-one.
- **next:** fix it.

## Bugfixes

### R-001 — the off-by-one is corrected
- **status:** {rstatus}
- **opened:** 2026-09-14
- **fix:** changed the loop bound.
- **verified:** it returns 4.
- **links:** {rlinks}
"""

CLOSED = ("| 2026-09-14 | D-001 | open | resolved | R-001 |\n"
          "| 2026-09-14 | R-001 | open | resolved | R-001 |")


def bugpair(dstatus='open', rstatus='resolved', rlinks='fixes D-001', changes='',
            cats=None):
    t = thread(BUG.format(dstatus=dstatus, rstatus=rstatus, rlinks=rlinks),
               changes=changes)
    return t.replace('alpha, beta', cats) if cats else t


class TestBugRegister(unittest.TestCase):
    """A bug is not a finding and not a blocker, and it lives in bugs/LOG.md only."""

    def test_a_bug_cannot_take_a_trust_tier(self):
        f = Fixture({'bugs': bugpair(dstatus='unfalsified')})
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('open or closed', r.stdout + r.stderr)

    def test_a_bugfix_must_name_the_bug_it_fixes(self):
        f = Fixture({'bugs': bugpair(rlinks='relates to D-001', changes=CLOSED)})
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('fixes D-0XX', r.stdout + r.stderr)

    def test_a_bugfix_may_close_itself(self):
        f = Fixture({'bugs': bugpair(changes=CLOSED)})
        f.run()
        self.assertEqual(f.run('--check').returncode, 0)

    def test_an_open_bug_is_listed_separately_from_blockers(self):
        f = Fixture({'bugs': bugpair()})
        s = f.state()
        self.assertIn('Open bugs', s)
        self.assertNotIn('D-001', s.split('Open bugs')[0].split('Open blockers')[-1]
                         if 'Open blockers' in s else '')

    def test_a_bug_in_a_thread_fails_even_with_the_register_present(self):
        """One home for a bug: bugs/LOG.md. A thread copy is a second source."""
        f = Fixture({'bugs': bugpair(changes=CLOSED),
                     't': bugpair(changes=CLOSED, cats='gamma, delta')})
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('outside the bug register', r.stdout + r.stderr)

    def test_a_bug_outside_the_register_is_caught(self):
        f = Fixture({'t': bugpair(changes=CLOSED)})
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('outside the bug register', r.stdout + r.stderr)

    def test_a_relocated_thread_copy_is_allowed(self):
        moved = CLOSED + ("\n| 2026-09-20 | D-001 | resolved | relocated | bugs/LOG.md D-001 |"
                          "\n| 2026-09-20 | R-001 | resolved | relocated | bugs/LOG.md R-001 |")
        f = Fixture({'bugs': bugpair(changes=CLOSED),
                     't': bugpair(changes=moved, cats='gamma, delta')})
        f.run()
        self.assertEqual(f.run('--check').returncode, 0)


class TestPlacement(unittest.TestCase):
    """Tool entries belong in the template; detail files must be cited and filled."""

    F = ('## Findings\n\n### F-001 — a claim\n- **status:** provisional\n'
         '- **opened:** 2026-09-14\n{cat}- **evidence:** seen.\n- **inference:** so.\n'
         '- **confidence:** high{note}\n{det}- **next:** none.\n')

    def test_a_tool_category_in_a_project_thread_fails(self):
        f = Fixture({'t': thread(self.F.format(cat='- **category:** tooling\n', note='',
                                               det=''))})
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('move it to system-design', r.stdout)

    def test_the_tool_thread_may_hold_tool_categories(self):
        body = thread(self.F.format(cat='- **category:** tooling\n', note='', det=''),
                      name='system-design').replace('alpha, beta', 'tooling, alpha')
        f = Fixture({'system-design': body})
        f.run()
        self.assertEqual(f.run('--check').returncode, 0)

    def test_the_template_root_may_hold_tool_categories(self):
        """The template is the tool's own deployment; `deploy/` is the marker."""
        body = thread(self.F.format(cat='- **category:** tooling\n', note='',
                                    det='')).replace('alpha, beta', 'tooling, alpha')
        f = Fixture({'t': body})
        os.makedirs(os.path.join(f.dir, 'deploy'))
        f.run()
        self.assertEqual(f.run('--check').returncode, 0)

    def test_an_uncited_detail_file_fails(self):
        f = Fixture({'t': thread(self.F.format(cat='', note='', det=''))})
        os.makedirs(os.path.join(f.dir, 'details', 't'))
        open(os.path.join(f.dir, 'details', 't', 'F-001.md'), 'w').write('# x\n\nbody\n')
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('no entry cites', r.stdout)

    def test_an_empty_detail_file_fails(self):
        det = '- **detail:** the table will not fit in the entry. details/t/F-001.md\n'
        f = Fixture({'t': thread(self.F.format(cat='', note='', det=det))})
        os.makedirs(os.path.join(f.dir, 'details', 't'))
        open(os.path.join(f.dir, 'details', 't', 'F-001.md'), 'w').write(
            '# F-001 — detail\n\n> boilerplate\n\n---\n\n')
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('no body', r.stdout)

    def test_a_bare_confidence_reads_as_pending(self):
        for note in ('', ' (.)', ' .'):
            f = Fixture({'t': thread(self.F.format(cat='', note=note, det=''))})
            f.run()
            self.assertEqual(f.entries()['F-001']['confidence_note'], 'rationale pending')

    def test_an_entry_with_no_category_fails(self):
        body = self.F.format(cat='', note='', det='').replace('2026-09-14', '2026-09-21')
        f = Fixture({'t': thread(body)})
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('no category', r.stdout)

    def test_an_older_entry_with_no_category_is_only_advised(self):
        f = Fixture({'t': thread(self.F.format(cat='', note='', det=''))})
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 0)
        self.assertIn('no category', r.stdout)

    def test_uncategorized_is_allowed_and_advised_on(self):
        f = Fixture({'t': thread(self.F.format(cat='- **category:** uncategorized\n',
                                               note='', det=''))})
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 0)
        self.assertIn('uncategorized', r.stdout)

    def test_check_prints_every_advisory(self):
        body = self.F.format(cat='', note='', det='').replace('- **inference:** so.',
                                                             '- **inference:** it is 4242.')
        f = Fixture({'t': thread(body)})
        f.run()
        self.assertIn('NOTE t/LOG.md', f.run('--check').stdout)


class TestCategoryOwnership(unittest.TestCase):
    """A category belongs to one thread - the boundary rule the merge came out of."""

    BODY = ('## Findings\n\n### F-001 — a claim\n- **status:** provisional\n'
            '- **opened:** 2026-09-14\n- **category:** alpha\n- **evidence:** seen.\n'
            '- **inference:** so.\n- **confidence:** high\n- **next:** none.\n')

    def test_two_threads_declaring_one_category_fail(self):
        f = Fixture({'a': thread(self.BODY, name='a'),
                     'b': thread(self.BODY, name='b')})
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('belongs to one thread', r.stdout)

    def test_distinct_categories_pass(self):
        f = Fixture({'a': thread(self.BODY, name='a'),
                     'b': thread(self.BODY.replace('alpha', 'gamma'),
                                 name='b').replace('alpha, beta', 'gamma, delta')})
        f.run()
        self.assertEqual(f.run('--check').returncode, 0)

    def test_reserved_values_may_be_shared(self):
        body = self.BODY.replace('- **category:** alpha', '- **category:** uncategorized')
        f = Fixture({'a': thread(body, name='a'),
                     'b': thread(body, name='b').replace('alpha, beta',
                                                         'gamma, uncategorized')})
        f.run()
        self.assertEqual(f.run('--check').returncode, 0)


class TestRowOrderAndRepair(unittest.TestCase):
    """Effective status is the last row in file order, so order is load-bearing."""

    BODY = ('## Findings\n\n### F-001 — a claim\n- **status:** provisional\n'
            '- **opened:** 2026-09-14\n- **category:** alpha\n- **evidence:** seen.\n'
            '- **inference:** so.\n- **confidence:** high\n- **next:** none.\n')
    OUT = ("| 2026-09-18 | F-001 | provisional | superseded | — |\n"
           "| 2026-09-15 | F-001 | provisional | withdrawn | — |")

    def out_of_order(self):
        return Fixture({'t': thread(self.BODY, changes=self.OUT)})

    def test_out_of_order_rows_for_one_id_fail(self):
        f = self.out_of_order()
        f.run()
        r = f.run('--check')
        self.assertEqual(r.returncode, 1)
        self.assertIn('out of date order', r.stdout)

    def test_repair_reports_without_writing(self):
        f = self.out_of_order()
        f.run()
        before = open(os.path.join(f.dir, 't', 'LOG.md')).read()
        r = f.run('--repair')
        self.assertIn('WOULD FIX', r.stdout)
        self.assertEqual(before, open(os.path.join(f.dir, 't', 'LOG.md')).read())

    def test_repair_apply_fixes_the_order(self):
        f = self.out_of_order()
        f.run()
        f.run('--repair', '--apply')
        f.run()
        self.assertEqual(f.run('--check').returncode, 0)
        self.assertEqual(f.entries()['F-001']['status'], 'superseded')

    def test_repair_adds_a_missing_category(self):
        f = Fixture({'t': thread(self.BODY.replace('- **category:** alpha\n', ''))})
        f.run()
        f.run('--repair', '--apply')
        f.run()
        self.assertEqual(f.entries()['F-001']['category'], 'uncategorized')

    def test_repair_refuses_a_malformed_row(self):
        f = Fixture({'t': thread(self.BODY, changes="| Sept 15 | F-001 | x | withdrawn |")})
        f.run()
        self.assertIn('BY HAND', f.run('--repair').stdout)

    def test_repair_never_changes_a_status(self):
        rows = ("| 2026-09-15 | F-001 | provisional | withdrawn | — |\n"
                "| 2026-09-18 | F-001 | withdrawn | superseded | — |")
        f = Fixture({'t': thread(self.BODY, changes=rows)})
        f.run()
        was = f.entries()['F-001']['status']
        f.run('--repair', '--apply')
        f.run()
        self.assertEqual(was, f.entries()['F-001']['status'])


class TestStaleNextStep(unittest.TestCase):
    """An open entry's next step can be overtaken by a later finding."""

    BODY = """
## Findings

### F-001 — the thing was measured
- **status:** provisional
- **opened:** 2026-09-14
- **evidence:** measured it.
- **inference:** it holds.
- **confidence:** high
- **links:** resolves B-001
- **next:** none.

## Blockers

### B-001 — the measurement is missing
- **status:** open
- **opened:** 2026-09-14
- **evidence:** nothing measured it.
- **inference:** a theory.
- **confidence:** high
- **next:** measure it.

### B-002 — something else
- **status:** open
- **opened:** 2026-09-14
- **evidence:** observed.
- **inference:** a theory.
- **confidence:** high
- **next:** do B-001's outstanding step first.
"""

    def test_next_citing_a_closed_entry_is_flagged(self):
        f = Fixture({'t': thread(self.BODY,
                                 changes='| 2026-09-15 | B-001 | open | resolved | F-001 |')})
        s = f.state()
        self.assertIn('may already be done', s)

    def test_next_citing_an_open_entry_is_not_flagged(self):
        f = Fixture({'t': thread(self.BODY)})
        self.assertNotIn('may already be done', f.state())

    def test_the_flag_is_advisory_and_does_not_fail_check(self):
        f = Fixture({'t': thread(self.BODY,
                                 changes='| 2026-09-15 | B-001 | open | resolved | F-001 |')})
        f.run()
        self.assertEqual(f.run('--check').returncode, 0)


# ---------------------------------------------------------------- voided ----

class TestVoided(unittest.TestCase):
    """A voided entry was filed wrong, so it never was part of the project: kept as filed,
    out of every state view, its defects reported not enforced; the voiding must say why."""
    BODY = ("## Findings\n\n"
            "### F-001 — malformed\n- **status:** open\n- **opened:** 2026-09-14\n"
            "- **evidence:** x\n- **inference:** sixteen\n- **confidence:** high\n\n"
            "### F-002 — refiled\n- **status:** open\n- **opened:** 2026-09-14\n"
            "- **evidence:** saw F-001 filed without a next step\n- **inference:** replaces F-001\n"
            "- **confidence:** high\n- **next:** z\n\n")

    def fx(self, changes):
        return Fixture({'t': thread(self.BODY, changes=changes)})

    def test_voided_without_reason_fails(self):
        f = self.fx('| 2026-09-14 | F-001 | open | voided | — |')
        r = f.run('--check'); self.assertNotEqual(r.returncode, 0)
        self.assertIn('voided without a reason', r.stdout + r.stderr)

    def test_voided_with_reason_is_clean_and_out_of_state(self):
        f = self.fx('| 2026-09-14 | F-001 | open | voided | F-002: no next step |')
        f.run(); r = f.run('--check')
        self.assertNotIn('F-001', (r.stdout + r.stderr).replace('F-001 filed', ''))
        self.assertNotIn('sixteen', f.read('STATE.md'))
        self.assertNotIn('F-001 —', f.read('STATE.md'))
        self.assertNotIn('F-001', f.entries())
        self.assertNotIn('F-001', f.read('ROUTER.md'))

    def test_audit_view_shows_defects_as_filed(self):
        f = self.fx('| 2026-09-14 | F-001 | open | voided | F-002: no next step |')
        out = f.run('--voided').stdout
        self.assertIn('F-001', out); self.assertIn('no next step', out)

    def test_resting_on_a_voided_entry_fails(self):
        body = self.BODY + ("### F-003 — leans\n- **status:** open\n- **opened:** 2026-09-14\n"
                            "- **evidence:** y\n- **inference:** per F-001\n- **confidence:** high\n- **next:** z\n\n")
        f = Fixture({'t': thread(body, changes='| 2026-09-14 | F-001 | open | voided | F-002: no next step |')})
        r = f.run('--check'); self.assertIn('F-003', r.stdout + r.stderr)
        self.assertIn('voided', r.stdout + r.stderr)

    def test_status_command_requires_reason(self):
        f = self.fx('')
        self.assertNotEqual(f.run('--status', 't', 'F-001', 'voided').returncode, 0)
        r = f.run('--status', 't', 'F-001', 'voided', '--reason', 'no next step', '--by', 'F-002')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('| F-001 | open | voided | F-002: no next step |', f.read('t', 'LOG.md'))

    def test_withdrawn_keeps_its_meaning(self):
        f = self.fx('| 2026-09-14 | F-001 | open | withdrawn | F-002 |')
        self.assertIn('| F-001 | withdrawn | F-002 |', f.state())


class TestFiling(unittest.TestCase):
    """What used to be found at the next --check is refused when it is filed."""
    F = ('--evidence', 'x', '--inference', 'y', '--confidence', 'high', '--next', 'z')

    def setUp(self):
        head = TestAddAndStatusCommands.HEAD.replace(
            '**Status:** active', '**Categories:** alpha, beta\n\n**Status:** active').replace(
            '## Status changes', '## Decisions\n\n---\n\n## Status changes')
        self.f = Fixture({'t': head})

    def add(self, *a, ok=True):
        r = self.f.run('--add', 't', *a)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def test_a_malformed_entry_is_refused_and_leaves_the_log_alone(self):
        before = self.f.read('t', 'LOG.md')
        self.assertIn('not declared', self.add('F', '--title', 'a', '--category', 'gamma', *self.F, ok=False))
        self.assertIn('no category', self.add('F', '--title', 'a', *self.F, ok=False))
        long = ('--evidence', 'x' * 700, *self.F[2:])
        self.assertIn('cap 600', self.add('F', '--title', 'a', '--category', 'alpha', *long, ok=False))
        self.assertIn('rationale', self.add('A', '--title', 'a', '--category', 'alpha', '--decidedby', 'me', ok=False))
        self.assertEqual(self.f.read('t', 'LOG.md'), before)

    def test_draft_files_it_anyway(self):
        self.assertIn('F-001', self.add('F', '--title', 'a', '--category', 'gamma', *self.F, '--draft'))

    def test_links_close_what_they_claim_to_close(self):
        self.add('B', '--title', 'b', '--category', 'alpha', *self.F)
        self.add('A', '--title', 'old rule', '--category', 'alpha', '--decidedby', 'me', '--rationale', 'r')
        self.assertIn('B-001 -> resolved', self.add('F', '--title', 'a', '--category', 'alpha', *self.F, '--links', 'resolves B-001'))
        self.assertIn('A-001 -> superseded', self.add('A', '--title', 'new rule', '--category', 'alpha', '--decidedby', 'me',
                                                      '--rationale', 'r', '--links', 'supersedes A-001'))
        self.assertIn('F-001 -> withdrawn', self.add('F', '--title', 'c', '--category', 'alpha', *self.F, '--links', 'refutes F-001'))
        self.f.run(); self.assertEqual(self.f.run('--check').returncode, 0, self.f.run('--check').stdout)

    def test_a_withdrawal_names_what_overturned_it(self):
        self.add('F', '--title', 'a', '--category', 'alpha', '--opened', '2026-09-14', *self.F)
        self.add('F', '--title', 'b', '--category', 'alpha', *self.F)
        for cause in ((), ('--cause', 'it was wrong'), ('--cause', 'F-099'), ('--cause', 'F-001')):
            r = self.f.run('--status', 't', 'F-001', 'withdrawn', *cause)
            self.assertNotEqual(r.returncode, 0, cause); self.assertIn('voided', r.stderr)
        self.assertEqual(self.f.run('--status', 't', 'F-001', 'withdrawn', '--cause', 'F-002').returncode, 0)

    def test_a_same_day_withdrawal_asks_whether_it_was_misfiled(self):
        self.add('F', '--title', 'a', '--category', 'alpha', *self.F); self.add('F', '--title', 'b', '--category', 'alpha', *self.F)
        r = self.f.run('--status', 't', 'F-001', 'withdrawn', '--cause', 'F-002')
        self.assertNotEqual(r.returncode, 0); self.assertIn('filed the same day', r.stderr)
        self.assertEqual(self.f.run('--status', 't', 'F-001', 'withdrawn', '--cause', 'F-002', '--overturned', 'a rerun gave the opposite').returncode, 0)
        self.f.run(); self.assertEqual(self.f.run('--check').returncode, 0, self.f.run('--check').stdout)

    def test_a_hand_written_withdrawal_without_a_cause_fails_the_check(self):
        for day, code in (('2026-12-20', 0), ('2026-12-27', 1)):       # older rows are left alone
            f = Fixture({'t': thread(TestVoided.BODY.split('### F-002')[0].replace('high\n', 'high\n- **next:** z\n'),
                                     changes=f'| {day} | F-001 | open | withdrawn | wrong thread |')})
            f.run(); r = f.run('--check'); self.assertEqual(r.returncode, code, r.stdout)

    def test_voiding_names_what_was_resting_on_it(self):
        self.add('F', '--title', 'a', '--category', 'alpha', *self.F)
        self.add('F', '--title', 'b', '--category', 'alpha', '--evidence', 'x', '--inference', 'per F-001', '--confidence', 'low', '--next', 'z')
        self.assertNotEqual(self.f.run('--status', 't', 'F-001', 'voided', '--reason', 'oops').returncode, 0, 'a reason says something')
        r = self.f.run('--status', 't', 'F-001', 'voided', '--reason', 'filed in the wrong thread')
        self.assertIn('F-002', r.stdout)

    def test_version(self): self.assertRegex(self.f.run('--version').stdout, r'^\d+\.\d+\.\d+')


if __name__ == '__main__':
    unittest.main(verbosity=2)
