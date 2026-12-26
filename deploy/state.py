#!/usr/bin/env python3
"""state.py - regenerate STATE.md from the thread logs.

    python3 state.py            regenerate STATE.md and entries.csv
    python3 state.py --check    validate only; exit 1 on a violation, 0 if clean
    python3 state.py --add ...  append an entry, allocating the next free id
    python3 state.py --status ... append a row to a thread's Status changes table

--add and --status exist so that logging a fact the moment it is observed costs one
short command rather than re-reading a file and re-typing its markdown. That matters:
evidence written from memory several turns later is where figures drift, and a blocker
theory written after the answer is known is a rationalisation rather than a prediction.

STATE.md is derived. Never edit it; edit a LOG.md and re-run this.

    cd research && python3 state.py

Design intent: STATE.md carries the FULL record of everything still open —
evidence included — so an agent can take its whole working context from this one
file and never read a log full of closed and superseded entries. Closed work
appears only as a one-line tombstone. Every claim cites its entry id and the
log line it lives on, so an agent knows exactly which record to update before it
opens anything.

Resolution rules, in order:
  - an entry's status is the LAST row in its thread's Status changes table
    naming that entry; if there is none, the status field on the entry itself
  - an entry is INCOMPLETE if it is open with no evidence, or is an open blocker
    with no inference, or is open with no next step, or is claimed resolved by
    some finding's links without a matching Status changes row
  - findings that are superseded, withdrawn or resolved are tombstoned, not shown
"""
import collections
import csv, os, re, sys, datetime as dt

# RESEARCH_HOME lets the tests point the tool at a fixture directory. In normal
# use it is unset and the tool operates on the folder it lives in.
HERE = os.environ.get('RESEARCH_HOME') or os.path.dirname(os.path.abspath(__file__))
# a folder whose name starts with _ is a skeleton, not a thread. _template is the
# thread skeleton; _bug-template is the bug register's, copied to bugs/ on install.
SKIP = {'_template', '_bug-template'}
FIELD = re.compile(r'^- \*\*(?P<k>[a-z ]+):\*\*\s*(?P<v>.*)$')
HEAD = re.compile(r'^### (?P<id>[FBQCDRA]-\d+)\s*[—-]\s*(?P<title>.+?)\s*$')
META = re.compile(r'^\*\*(?P<k>[A-Za-z ]+):\*\*\s*(?P<v>.*)$')
ACT = re.compile(r'(resolves|supersedes|refutes|challenges|fixes)\s+([FBQCDRA]-\d+)')
VERSION = '1.1.0'
# From this date a withdrawal names the entry that overturned it. Without one nobody can tell
# whether the claim fell or was only misfiled, and those are different statuses.
WITHDRAW_FROM = '2026-12-26'
CITE = re.compile(r'\b([FBQCDRA]-\d{3})\b')
LIVE = ('open', 'provisional', 'unfalsified', 'load-bearing', 'attested', 'standing',
        'adopted')
# A = decision: prescribed knowledge. True because someone decided it, not because it
# survived attack. adopted -> superseded/withdrawn; no tier, no next.
DECISION_STATUSES = ('adopted', 'superseded', 'withdrawn', 'voided')
# confidence is a controlled vocabulary so it groups; anything after the term is
# kept as a free-text note rather than being allowed to pollute the column
CONFIDENCE = ('high', 'medium', 'low')
# status is a controlled vocabulary for the same reason confidence is
# 'established' is a finding that is current and needs no further action - without it a
# finding has nowhere to go, stays 'open' forever, and must carry a next step forever
# The default posture is that a claim is NOT established. Nothing is promoted by
# being agreed with; a claim rises only by surviving genuine attempts to break it,
# or by resting on a document of record supplied from outside.
#
# Failure to falsify is not truth. 'load-bearing' means we tried and failed, which
# is the strongest thing a reasoning process can say about its own output.
# 'relocated' is neither wrong nor closed: the entry now lives in another folder.
# It tombstones locally with a pointer, so the record of where it went survives.
STATUSES = ('open', 'provisional', 'unfalsified', 'load-bearing', 'attested', 'relocated',
            'resolved', 'superseded', 'withdrawn', 'abandoned', 'standing', 'adopted',
            'voided')
# 'voided': the FILING was wrong - malformed, wrong thread, mistaken -
# so the entry never was part of the project. Distinct from 'withdrawn', a sound claim later
# overturned, which stays as a tombstone. Voided entries are audit records only.
TRUSTED = ('unfalsified', 'load-bearing', 'attested')
# how far up the ladder a status sits, for spotting a claim that has earned a
# tier it was never given. 'attested' is not on this ladder - it is the other
# route, and no number of attempts earns it.
TIER_RANK = {'provisional': 0, 'unfalsified': 1, 'load-bearing': 2}
# display order for findings: best-established first, and within a tier the
# newest first. A long thread's most current findings were arriving at the
# bottom of a 47-entry list, and a cold session missed a key finding.
TIER_ORDER = {'attested': 0, 'load-bearing': 1, 'unfalsified': 2,
              'established': 3, 'open': 4, 'provisional': 5}
# A challenge is an ATTEMPT TO FALSIFY. Disconfirmation is the stance every one of
# these takes, not a type of its own. The type says by what means.
#
# GROUNDED types put the claim against something outside the reasoning - a document,
# an arithmetic result, a date, an independent measurement. INTRINSIC types are the
# model arguing with itself, which the self-correction literature finds unreliable
# and sometimes harmful. Intrinsic attempts are recorded but never promote alone.
GROUNDED_TYPES = {
    'primary': 'go to the document behind the claim - does it say what was claimed?',
    'recompute': 'redo the arithmetic from the evidence - does it reconcile?',
    'currency': 'does it still hold, and as of what date?',
    'replicate': 'does an independent source or measurement reach the same figure?',
}
INTRINSIC_TYPES = {
    'scope': 'does the claim generalise as stated - sample, geography, timeframe?',
    'alternative': 'is there another explanation for the same evidence?',
}
CHALLENGE_TYPES = {**GROUNDED_TYPES, **INTRINSIC_TYPES}
# The outcome describes what happened to the TARGET, not to the challenge. 'broke'
# means the target did not survive; it never means the challenge failed. Rendered
# in full because the bare word was misread in testing.
OUTCOMES = ('held', 'broke', 'inconclusive')
OUTCOME_READS = {'held': 'survived', 'broke': 'falsified',
                 'inconclusive': 'inconclusive'}
_ALL_IDS = set()          # populated per thread by resolve(); see the target check
_THREAD_CATS = set()      # the categories this thread declares in its header
DEPENDED_ON = 2       # dependents at which an entry ought to have been attacked

# ---- compression -----------------------------------------------------------
# An entry is a claim, not an essay. Each section has a ceiling; anything that
# genuinely needs more moves to its own detail file, and the entry keeps only a
# pointer plus one sentence saying why the compressed form is insufficient.
# Caps bind entries opened on or after CAPS_FROM, so existing logs stay valid
# and only new writing is held to them.
CAPS_FROM = '2026-09-20'
CAPS = {'evidence': 600, 'inference': 400, 'next': 200, 'why it matters': 400,
        'found': 400, 'tried': 400, 'would falsify': 240, 'symptom': 400,
        'cause': 400, 'fix': 300, 'detail': 200}
DETAIL_DIR = 'details'          # details/<thread>/<ID>.md
CATEGORY_MAX = 12               # a facet stops being a facet past this many values
ID_RE = re.compile(r'^[FBQCDRA]-\d{3}$')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def esc(v):
    """A pipe in a title would silently add columns to a markdown table."""
    return str(v).replace('|', r'\|')


def days_between(a, b):
    try:
        return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days
    except (ValueError, TypeError):
        return ''
KIND = {'F': 'finding', 'B': 'blocker', 'Q': 'question', 'C': 'challenge',
        'D': 'bug', 'R': 'bugfix', 'A': 'decision'}
# A bug and a blocker are different animals. A blocker stops the research; a bug is a
# defect in the thing being built and can sit open indefinitely without stopping
# anything. Keeping them apart is what stops a defect register from poisoning findings.
# Bugs and bugfixes live in ONE place: the bug log. A thread that finds a defect cites
# it as `bugs D-004`. The earlier rule recorded every bug twice and _bug_drift() kept the
# copies in step; 15 pairs accumulated and the register was never the single source it
# was meant to be (system-design, 2026-09-20). A D or R entry anywhere but the bug log
# now fails --check unless it has been relocated.
BUG_LOG = 'bugs'
# The research tool's own subject matter. Entries about it belong in the template's
# system-design thread, not in a project; a project thread declaring one of these
# categories fails --check. Exempt: the thread that exists to hold them.
TOOL_THREAD = 'system-design'
TOOL_CATEGORIES = {'context-window', 'trust-ladder', 'record-integrity', 'tooling'}
PENDING_NOTE = 'rationale pending'
CATEGORY_FROM = '2026-09-20'      # category required for entries opened on or after this
UNCATEGORIZED = 'uncategorized'   # a parking bucket, advised on every pass
RELOCATED_CAT = 'relocated'       # the entry's topic lives with its copy elsewhere
RESERVED_CATS = (UNCATEGORIZED, RELOCATED_CAT)   # valid in any thread, declared or not
CLOSED_MOVES = ('relocated',)
QUEUED = ('F', 'B', 'Q', 'C', 'D', 'R', 'A')
DETAIL = ['category', 'decided by', 'rationale', 'rejected', 'symptom', 'cause', 'fix', 'verified',
          'evidence', 'inference', 'confidence', 'why it matters', 'attestation',
          'type', 'target', 'would falsify', 'tried', 'found', 'outcome', 'links',
          'next']


def parse(path):
    """Fields wrap across lines; a line that is not a new field, heading, section
    or table row continues the field above it."""
    entries, meta, changes, stops, sections = [], {}, [], [], set()
    cur = section = open_key = open_bag = None
    commented = False
    for n, line in enumerate(open(path), 1):
        line = line.rstrip('\n'); stripped = line.strip()
        # an entry wrapped in an HTML comment is inert - that is how the skeleton
        # ships placeholders, and how you park a draft entry without it counting
        if stripped.startswith('<!--'):
            commented = '-->' not in stripped
            continue
        if commented:
            if '-->' in stripped:
                commented = False
            continue
        if line.startswith('## '):
            section, open_key = line[3:].strip().lower(), None
            sections.add(section)
        h = HEAD.match(line)
        if h:
            cur = {'id': h['id'], 'title': h['title'], 'line': n, 'body': {}}
            entries.append(cur); open_key = None
            continue
        f = FIELD.match(stripped) if cur is not None else None
        if f:
            open_bag, open_key = cur['body'], f['k'].strip()
            open_bag[open_key] = f['v'].strip()
            continue
        m = META.match(stripped)
        if m and not entries:
            open_bag, open_key = meta, m['k'].strip().lower()
            open_bag[open_key] = m['v'].strip()
            continue
        if (open_key and stripped and not stripped.startswith(('|', '#', '>', '---'))
                and not stripped.startswith('- **')):
            open_bag[open_key] = (open_bag[open_key] + ' ' + stripped).strip()
            continue
        if not stripped:
            open_key = None
        if line.startswith('|') and section in ('status changes', 'stops'):
            cells = [c.strip() for c in line.strip('|').split('|')]
            if not cells or set(''.join(cells)) <= set('-: ') or cells[0].lower() == 'date':
                continue
            (changes if section == 'status changes' else stops).append(cells)
    return meta, entries, changes, stops, sections


def resolve(entries, changes, meta=None):
    global _THREAD_CATS
    _THREAD_CATS = {c.strip().lower()
                    for c in re.split(r'[,;]', (meta or {}).get(CATEGORY_HEADER, ''))
                    if c.strip()}
    latest = {}
    for row in changes:
        if len(row) >= 4 and re.match(r'[FBQCDRA]-\d+', row[1]):
            latest[row[1]] = (row[0], row[3], row[4].strip() if len(row) > 4 else '')
    by_id = {e['id']: e for e in entries}
    for e in entries:
        d, st, cause = latest.get(e['id'], (None, None, ''))
        e['status_raw'] = (st or e['body'].get('status', 'open')).strip()
        e['status'] = e['status_raw'].lower()
        e['changed'], e['cause'] = d, cause
        e['acts'] = ACT.findall(e['body'].get('links', ''))
        raw = e['body'].get('confidence', '').strip()
        term = re.match(r'\s*(high|medium|low)\b', raw, re.I)
        e['confidence'] = term.group(1).lower() if term else ''
        e['confidence_note'] = raw[term.end():].lstrip(' -—,;:').strip() if term else raw
        # an assessed confidence with no rationale is pending, not missing
        if e['confidence'] and e['confidence_note'].strip(' ().') == '':
            e['confidence_note'] = PENDING_NOTE
    for e in entries:
        for verb, target in e['acts']:
            if target in by_id:
                by_id[target].setdefault('claimed_by', []).append((verb, e['id']))

    # challenges attach to their target, and carry a typed outcome
    global _ALL_IDS
    _ALL_IDS = set(by_id)
    for e in entries:
        if e['id'][0] != 'C':
            continue
        e['ctype'] = e['body'].get('type', '').strip().lower()
        e['outcome'] = e['body'].get('outcome', '').strip().lower()
        tgt = e['body'].get('target', '').strip()
        m = CITE.search(tgt)
        e['target'] = m.group(1) if m else tgt
        if e['target'] in by_id:
            by_id[e['target']].setdefault('challenges', []).append(e)

    # load-bearing-ness is DERIVED: how many other entries cite this one anywhere.
    # It is what tells you which facts deserve a challenge, and scrutiny is scarce.
    for e in entries:
        e.setdefault('challenges', [])
        e['dependents'] = set()
    for e in entries:
        if e['status'] == 'voided':      # not part of the project
            continue
        text = ' '.join(v for k, v in e['body'].items() if k != 'target')
        for cited in set(CITE.findall(text)) | {t for _, t in e['acts']}:
            if cited in by_id and cited != e['id'] and e['id'][0] != 'C':
                by_id[cited]['dependents'].add(e['id'])

    for e in entries:
        b = e['body']; bad = []; notes = []
        if e['status'] in LIVE:
            if e['id'][0] in 'FB' and not b.get('evidence'):
                bad.append('no evidence')
            if e['id'][0] == 'C':
                if e['ctype'] not in CHALLENGE_TYPES:
                    bad.append(f"type must be one of {'/'.join(CHALLENGE_TYPES)} "
                               f"(got: {b.get('type', '')!r})")
                if e['outcome'] not in OUTCOMES:
                    bad.append(f"outcome must be one of {'/'.join(OUTCOMES)} "
                               f"(got: {b.get('outcome', '')!r})")
                if not b.get('tried'):
                    bad.append('no "tried" - a challenge must say what was attempted')
                if not b.get('found'):
                    bad.append('no "found" - a challenge must say what it turned up')
                if not b.get('would falsify'):
                    bad.append('no "would falsify" - state, before attempting, what '
                               'result would have broken the claim. An attempt that '
                               'could not have failed has no power and proves nothing')
                if not e['target']:
                    bad.append('no target')
                elif e['target'] not in _ALL_IDS:
                    bad.append(f"target {e['target']} does not exist in this thread")
            if e['id'][0] == 'B' and not b.get('inference'):
                bad.append('no theory')
            if e['id'][0] == 'D':
                if not b.get('symptom'):
                    bad.append('no symptom - a bug must say what was observed, '
                               'observation only')
                if not b.get('cause'):
                    notes.append('no cause yet - an uncharacterised bug is a guess '
                                 'about where to look')
            if e['id'][0] == 'A':
                if not b.get('decided by'):
                    bad.append('no "decided by" - a decision names who made it')
                if not b.get('rationale'):
                    bad.append('no rationale - a decision says why')
                if e['status'] not in DECISION_STATUSES:
                    bad.append(f"a decision is adopted, superseded or withdrawn; trust tiers "
                               f"apply to claims, not choices (got: {e['status_raw']!r})")
            if not b.get('next') and e['status'] == 'open':
                bad.append('no next step')
            if e['body'].get('opened') and not DATE_RE.match(e['body']['opened'].strip()):
                bad.append(f"opened must be YYYY-MM-DD (got: {e['body']['opened']!r})")
            elif not e['body'].get('opened'):
                bad.append('no opened date')
            if e['id'][0] == 'C' and not b.get('next') and e['status'] == 'open':
                bad = [x for x in bad if x != 'no next step']
            if e['id'][0] in 'FB' and not e['confidence']:
                bad.append(f"confidence must start with one of {'/'.join(CONFIDENCE)}"
                           + (f" (got: {b['confidence']!r})" if b.get('confidence')
                              else ' (missing)'))
            for verb, src in e.get('claimed_by', []):
                bad.append(f'{src} claims to {verb[:-1]} this, but no status row')
        # a blocker and a bug are open or closed. A trust tier on either would say how
        # sure we are the obstacle is real, which is the opposite axis from how close it
        # is to being gone - and state.py routes on 'open', so a promoted one silently
        # leaves the queue without being tombstoned
        if e['id'][0] in 'BD' and e['status'] in TRUSTED:
            bad.append(f"a {KIND[e['id'][0]]} is open or closed; trust tiers apply to "
                       f"claims, not to obstacles (got: {e['status_raw']!r})")
        if e['id'][0] == 'R':
            fixed = [t for v, t in e['acts'] if v == 'fixes']
            if not fixed:
                bad.append('a bugfix must carry "links: fixes D-0XX" - a fix with no '
                           'bug is an undocumented change')
            elif any(not t.startswith('D-') for t in fixed):
                bad.append('a bugfix fixes a bug (D-0XX), nothing else')
            if e['status'] in ('open',) + TRUSTED:
                bad.append('a bugfix is written when the fix lands, so it is born '
                           'closed - status should be resolved, and the same pass '
                           'closes the bug it fixes')
        # --- you may not keep building on something nobody has attacked ----
        # One dependent is exploration. A second is reliance, and reliance on an
        # unattacked claim is how a wrong finding becomes load-bearing quietly.
        # Fires on NEW reliance: existing dependents are grandfathered, but the
        # moment another entry is written that rests on this, it must be attacked.
        fresh = [d for d in e['dependents']
                 if (by_id.get(d, {}).get('body', {}).get('opened') or '') >= CAPS_FROM]
        if (e['id'][0] in 'FB' and e['status'] in LIVE
                and len(e['dependents']) >= DEPENDED_ON and fresh
                and not e['challenges'] and not b.get('building-on-untested')):
            bad.append(f"{len(e['dependents'])} entries now rest on this "
                       f"({', '.join(sorted(fresh))} written since the rule landed) and "
                       f"nothing has tried to break it - attack it, or add "
                       f"'building-on-untested' naming what you accept if it is wrong")

        if e['status'] == 'withdrawn' and (e['changed'] or '') >= WITHDRAW_FROM and \
                not ID_RE.match((e['cause'] or '').split(':')[0].strip()):
            bad.append('withdrawn without naming the entry that overturned it. If the filing was '
                       'the mistake, void it: --status <thread> <id> voided --reason "<why>"')

        # --- category: the navigation facet -------------------------------
        cat = (b.get('category') or '').strip().lower()
        e['category'] = cat
        if True:
            if not cat:
                (bad if (b.get('opened') or '') >= CATEGORY_FROM else notes).append(
                    'no category - one of the thread\'s declared categories, or '
                    '`uncategorized` until it has one')
            elif cat in RESERVED_CATS:
                pass
            elif _THREAD_CATS and cat not in _THREAD_CATS:
                bad.append(f"category {cat!r} is not declared in the thread header "
                           f"(declared: {', '.join(sorted(_THREAD_CATS))})")

        # --- section caps: a claim, not an essay --------------------------
        opened = (b.get('opened') or '').strip()
        if opened >= CAPS_FROM:
            over = [(k, len(b[k])) for k, lim in CAPS.items()
                    if b.get(k) and len(b[k]) > lim]
            for k, n in over:
                if k == 'detail':
                    bad.append(f'detail pointer is {n} chars; it is one sentence of '
                               f'justification plus a path, cap {CAPS[k]}')
                elif not b.get('detail'):
                    bad.append(f'{k} is {n} chars, cap {CAPS[k]} - compress it, or move '
                               f'the long form to a detail file and cite it in "detail"')
        # a detail pointer must name a file that exists and say why it is needed
        if b.get('detail'):
            d = b['detail']
            m = re.search(r'([\w./-]+\.md)', d)
            if not m:
                bad.append('detail must name a file, e.g. '
                           'details/<thread>/<ID>.md - one sentence, then the path')
            else:
                path = os.path.join(HERE, m.group(1))
                if not os.path.exists(path):
                    bad.append(f'detail cites {m.group(1)}, which does not exist')
                if len(d.replace(m.group(1), '').strip(' -—.,')) < 12:
                    bad.append('detail names a file but gives no reason - one sentence '
                               'on why the compressed entry is insufficient')

        if e['status'] not in STATUSES:
            bad.append(f"status must be one of {'/'.join(STATUSES)} "
                       f"(got: {e['status_raw']!r})")
        if not ID_RE.match(e['id']):
            bad.append(f"id must look like F-001 (got: {e['id']!r})")
        for verb, target in e['acts']:
            if target == e['id']:
                bad.append(f'{verb} itself')

        # --- nothing is promoted by agreement; only by surviving attack ----
        held = [c for c in e['challenges'] if c['outcome'] == 'held']
        kinds = {c['ctype'] for c in held if c['ctype'] in CHALLENGE_TYPES}
        grounded = {k for k in kinds if k in GROUNDED_TYPES}
        e['held'], e['kinds'], e['grounded'] = held, kinds, grounded
        if e['status'] == 'unfalsified' and not held:
            bad.append('unfalsified needs a falsification attempt it survived; '
                       'none recorded')
        if e['status'] == 'unfalsified' and held and not grounded:
            bad.append(f"unfalsified needs at least one GROUNDED attempt "
                       f"({'/'.join(GROUNDED_TYPES)}); only intrinsic ones recorded: "
                       f"{', '.join(sorted(kinds))}")
        if e['status'] == 'load-bearing':
            if len(kinds) < 2 or not grounded:
                bad.append(
                    f'load-bearing needs two surviving attempts of DIFFERENT types, at '
                    f'least one of them grounded '
                    f"({'/'.join(GROUNDED_TYPES)}). Has {len(held)} survived, "
                    f"{len(kinds)} distinct type{'' if len(kinds) == 1 else 's'}"
                    + (f" ({', '.join(sorted(kinds))})" if kinds else '')
                    + f", {len(grounded)} of them grounded")
        if e['status'] == 'attested' and not b.get('attestation'):
            bad.append('attested needs an "attestation" field naming the document of '
                       'record it rests on - a filing, batch code, process doc or '
                       'other external artifact, not a reasoning chain')
        if b.get('attestation') and e['status'] not in ('attested', 'superseded',
                                                        'withdrawn'):
            notes.append('carries an attestation but is not marked attested')

        # --- the other half of the same rule: the tool knows when a claim has
        # EARNED a tier and said nothing, so promotion went unused. A note, not a
        # failure - promotion is a judgement and a log is not wrong for holding
        # a finding back. But it must not be silent. See D-012.
        if e['id'][0] == 'F' and e['status'] in ('provisional', 'unfalsified'):
            earned = None
            if len(kinds) >= 2 and grounded:
                earned = 'load-bearing'
            elif held and grounded:
                earned = 'unfalsified'
            if earned and TIER_RANK[earned] > TIER_RANK[e['status']]:
                notes.append(
                    f"has earned {earned} and is still {e['status']}: "
                    f"{len(held)} surviving attempt{'' if len(held) == 1 else 's'} "
                    f"({', '.join(sorted(kinds))}), {len(grounded)} grounded. "
                    f'Promote it with a status row citing the challenge, or say in a '
                    f'new entry why it is being held back')

        # An open entry's `next` can be overtaken by a later finding and nothing
        # says so: the entry is immutable and correct as written, but STATE.md
        # presents its next step as current work. That is how a cold session was
        # sent to redo an audit already answered - B-012's next cited B-001, and
        # F-023 had resolved B-001 the following pass. A next step that cites a
        # CLOSED entry is stale by construction, and that is mechanically checkable.
        # Only an ACTIONABLE next step can be stale. A finding whose next is "none"
        # and then points at the entry that took the work over is a pointer, not an
        # instruction, and flagging it buries the real cases in noise.
        nxt = (b.get('next') or '').strip()
        actionable = nxt and not re.match(r'none\b', nxt, re.I)
        # An unqualified id resolves within THIS thread. When an author means
        # another thread's B-001 they must write `api-probe B-001`, because
        # ids are per-thread and a bare one is ambiguous across a project with
        # several logs - see the standing entry on cross-thread citation.
        if e['status'] in LIVE and actionable:
            for cited in set(CITE.findall(nxt)):
                # qualified with another thread's name - `api-probe B-001` or
                # `api-probe/B-001` - so it is not this thread's id. Thread
                # names are hyphenated slugs, which is what makes this decidable.
                if re.search(r'[a-z]+(?:-[a-z]+)+[ /`]*' + re.escape(cited), nxt):
                    continue
                if cited == e['id']:
                    continue
                tgt = by_id.get(cited)
                if tgt is not None and tgt['status'] not in LIVE:
                    notes.append(f"next step cites {cited}, which is now "
                                 f"{tgt['status']} - this next step may already be "
                                 f"done; supersede it rather than repeating it")

        # Every entry carries a category. `uncategorized` is a legitimate value and
        # a parking bucket, not an escape hatch: it is advised on every pass so the
        # list gets worked down instead of settling.
        if e.get('category') == UNCATEGORIZED:
            notes.append('category is `uncategorized` - give it a topic, or add one to '
                         "the thread's header if none of them fit")

        # --- advisory notes: never fail the build, always visible ---------
        if (len(e['dependents']) >= DEPENDED_ON and e['id'][0] in 'FB'
                and e['status'] in ('open', 'settled')):
            notes.append(f"{len(e['dependents'])} entries depend on this and it is only "
                         f"{e['status']} - challenge it before relying on it further")
        # entry ids are citations, not quantities - strip them before looking
        # for numbers, or every reference to F-001 reads as the number 001
        # a digit glued to letters is part of a name (Win32, x86, O3), not a quantity
        nums = lambda t: set(re.findall(r'(?<![A-Za-z0-9_])\d[\d,.]*',
                                        CITE.sub(' ', t or '').replace('-', ' ')))
        derived = nums(b.get('inference', '')) - nums(b.get('evidence', ''))
        derived = {d.strip('.,') for d in derived}
        derived = {d for d in derived if len(d) > 1}
        if derived and e['id'][0] in 'FB':
            notes.append('numbers in the inference that the evidence does not state: '
                         + ', '.join(sorted(derived)[:6])
                         + ' - computed, not observed; recompute before relying on it')
        e['incomplete'], e['notes'] = bad, notes
    # a voided entry is an audit record, not state. It is kept exactly
    # as filed - its defects are recorded, never enforced - and the voiding itself must
    # be well-formed. Integrity (ids, dates, row order) is still checked by check().
    wd = {e['id'] for e in entries if e['status'] == 'voided'}
    for e in entries:
        if e['id'] in wd:
            e['defects'], e['incomplete'], e['notes'] = e['incomplete'], [], []
            if (e['cause'] or '').strip() in ('', '—', '-'):
                e['incomplete'].append('voided without a reason - append a voided row with '
                                       '--reason (and --by <replacement id> when there is one)')
        else:
            # acting on a voided entry (refutes, supersedes...) is how it came to be voided;
            # citing one as evidence or basis is resting on something that isn't part of the project.
            # The replacement named in the voided row may say what it replaces.
            e['defects'] = []
            acted = {t for _, t in e['acts']}
            # evidence may observe a voided entry (audit, investigation); nothing else may rest on it
            text = ' '.join(v for k, v in e['body'].items() if k not in ('target', 'links', 'evidence'))
            for t in sorted(set(CITE.findall(text)) & wd - acted):
                if (by_id[t]['cause'] or '').split(':')[0].strip() != e['id']:
                    e['incomplete'].append(f'cites {t}, which is voided - cite its replacement')
    return entries


def render_entry(e, rel):
    out = [f"#### {e['id']} — {e['title']}",
           f"`{rel}:{e['line']}` · status **{e['status']}**"
           + (f" · opened {e['body']['opened']}" if e['body'].get('opened') else '')
           + (f" · confidence {e['confidence']}" if e['confidence'] else '')
           + (f" ({e['confidence_note']})" if e['confidence_note'] else '')]
    if e['acts']:
        out[-1] += ' · ' + '; '.join(f'{v} {t}' for v, t in e['acts'])
    if e.get('dependents'):
        out[-1] += (f" · **depended on by {len(e['dependents'])}** "
                    f"({', '.join(sorted(e['dependents']))})")
    if e.get('held'):
        out[-1] += (' · survived: ' +
                    ', '.join(f"{c['ctype']}{'' if c['ctype'] in GROUNDED_TYPES else '*'}"
                              f" ({c['id']})"
                              for c in sorted(e['held'], key=lambda x: x['id'])))
    out.append('')
    for k in DETAIL:
        if k in ('confidence', 'links'):
            continue
        v = e['body'].get(k)
        if v:
            out.append(f'- **{k}:** {v}')
    if e['incomplete']:
        out.append(f"- **incomplete:** {', '.join(e['incomplete'])}")
    for n in e.get('notes', []):
        out.append(f'- **note:** {n}')
    out.append('')
    return out


REQUIRED_HEADER = ['question', 'end state', 'named failure states', 'benchmark', 'budget']
# Declared once per thread: **Categories:** database, resume, outreach
# Low cardinality on purpose - these are partition keys, not labels.
CATEGORY_HEADER = 'categories'
# without this table there is nowhere to record a status change, and every entry is
# frozen at whatever its own field says - the append-only scheme quietly stops working
REQUIRED_SECTIONS = ['status changes']



def check():
    """Validate without writing. Exit 1 on any violation.

    Wire this into a pre-commit hook or CI to make the protocol enforced rather
    than merely instructed. Nothing else in this system can fail a pass.
    """
    threads = sorted(d for d in os.listdir(HERE)
                     if os.path.isdir(os.path.join(HERE, d)) and not d.startswith('_')
                     and d not in SKIP
                     and os.path.exists(os.path.join(HERE, d, 'LOG.md')))
    problems = []
    earned = []        # advisory: tiers a claim reached and was never given
    advis = []         # every other advisory - printed, never fails
    bugreg = {}
    alltents = {}
    declared = {}
    for t in threads:
        rel = f'{t}/LOG.md'
        meta, entries, changes, _, sections = parse(os.path.join(HERE, t, 'LOG.md'))
        entries = resolve(entries, changes, meta)
        bugreg[t] = {e['id']: e['status'] for e in entries if e['id'][0] in 'DR'}
        alltents[t] = entries
        declared[t] = {c.strip().lower() for c in
                       re.split(r'[,;]', meta.get(CATEGORY_HEADER, '')) if c.strip()}
        problems += _tool_drift(t, meta, entries)
        for e in entries:
            for n in e['notes']:
                if n.startswith('has earned'):
                    earned.append(f"{rel}:{e['line']}: {e['id']} {n}")
                else:
                    advis.append(f"{rel}:{e['line']}: {e['id']} {n}")
        for k in REQUIRED_HEADER:
            v = meta.get(k, '')
            if not v or v.startswith('<'):
                problems.append(f'{rel}: header field "{k}" is missing or unfilled')
        for sec in REQUIRED_SECTIONS:
            if sec not in sections:
                problems.append(f'{rel}: no "## {sec.title()}" section - '
                                f'status cannot be recorded')
        seen = {}
        for e in entries:
            if e['id'] in seen:
                problems.append(f"{rel}:{e['line']}: duplicate id {e['id']} "
                                f"(also at line {seen[e['id']]})")
            seen[e['id']] = e['line']
            for issue in e['incomplete']:
                problems.append(f"{rel}:{e['line']}: {e['id']} — {issue}")
        # a challenge that broke its target must have moved it out of the live set
        for e in entries:
            if e['id'][0] == 'C' and e.get('outcome') == 'broke':
                tgt = next((x for x in entries if x['id'] == e['target']), None)
                if tgt is not None and tgt['status'] in LIVE:
                    problems.append(f"{rel}:{e['line']}: {e['id']} broke {tgt['id']}, "
                                    f"but {tgt['id']} is still {tgt['status']} - "
                                    f'supersede or withdraw it')
        known = {e['id'] for e in entries}
        for row in changes:
            if row and row[0] != '—' and not DATE_RE.match(row[0]):
                problems.append(f'{rel}: status change date {row[0]!r} is not YYYY-MM-DD')
            if len(row) >= 4 and row[3].strip().lower() not in STATUSES:
                problems.append(f'{rel}: status change sets {row[3]!r}, which is not one '
                                f"of {'/'.join(STATUSES)}")
            if len(row) >= 2 and re.match(r'[FBQCDRA]-\d+', row[1]) and row[1] not in known:
                problems.append(f'{rel}: status change names {row[1]}, which has no entry')
            if len(row) > 4 and re.match(r'[FBQCDRA]-\d+', row[4]):
                if row[4].split(':')[0].strip() not in known:   # '<id>: reason' is allowed
                    problems.append(f'{rel}: status change caused by {row[4]}, '
                                    f'which has no entry')
                # a bugfix is the one entry that legitimately closes itself: it is
                # written when the fix lands, so the same row that records the fix
                # records its own closure
                if row[4] == row[1] and not row[1].startswith('R-'):
                    problems.append(f'{rel}: {row[1]} is recorded as causing its own '
                                    f'status change')
    problems += _bug_drift(bugreg)
    problems += _row_order(threads)
    problems += _category_overlap(declared)
    advis += _boundary_drift(alltents)
    problems += _detail_drift(alltents)
    # ignore the generated-on line; a re-run on a later day is not staleness
    norm = lambda t: [l for l in t.splitlines() if not l.startswith('Generated ')]
    for name, fn in (('STATE.md', build), ('ROUTER.md', build_router)):
        path = os.path.join(HERE, name)
        if (not os.path.exists(path)
                or norm(open(path).read()) != norm(fn(threads, write=False))):
            problems.append(f'{name} is stale or missing - run: python3 state.py')
    for p in problems:
        print(f'FAIL {p}')
    # Advisories never change the exit code. A log is not wrong for holding a
    # finding at a lower tier than it earned - that is a judgement. It is wrong
    # for nobody to have looked.
    for a in earned + advis:
        print(f'NOTE {a}')
    tail = (f' {len(earned)} finding(s) have earned a tier they were never given.'
            if earned else '') + (f' {len(advis)} advisory note(s).' if advis else '')
    print((f'\n{len(problems)} problem(s) across {len(threads)} thread(s).'
           if problems else f'clean - {len(threads)} thread(s).') + tail)
    return 1 if problems else 0


ROW_COLS = ['thread', 'id', 'kind', 'category', 'status', 'opened', 'changed', 'days_open',
            'confidence', 'confidence_note', 'load', 'dependents', 'challenges_held',
            'challenge_types', 'grounded_types', 'would_falsify', 'attestation',
            'challenge_type', 'challenge_target', 'challenge_outcome',
            'caused_by', 'acts', 'links_to', 'incomplete', 'notes', 'line', 'title']


def rows_for(thread, entries):
    """One row per entry. The log is the fact table; this materialises it so the
    research history can be queried like anything else - how long blockers stay
    open, which threads close what they open, whether opening theories hold."""
    out = []
    for e in sorted(entries, key=lambda x: (x['id'][0], int(x['id'][2:]))):
        out.append({
            'thread': thread, 'id': e['id'], 'kind': KIND.get(e['id'][0], ''),
            'status': e['status'], 'opened': e['body'].get('opened', ''),
            'changed': e['changed'] or '',
            'days_open': days_between(e['body'].get('opened', ''),
                                      e['changed'] or dt.date.today().isoformat()),
            'confidence': e['confidence'],
            'category': e.get('category', ''),
            'confidence_note': e['confidence_note'],
            'caused_by': e['cause'], 'acts': ' '.join(f'{v}:{t}' for v, t in e['acts']),
            'links_to': ' '.join(t for _, t in e['acts']),
            'load': len(e.get('dependents', ())),
            'dependents': ' '.join(sorted(e.get('dependents', ()))),
            'challenges_held': len(e.get('held', ())),
            'challenge_types': ' '.join(sorted(e.get('kinds', ()))),
            'grounded_types': ' '.join(sorted(e.get('grounded', ()))),
            'would_falsify': e['body'].get('would falsify', ''),
            'attestation': e['body'].get('attestation', ''),
            'challenge_type': e.get('ctype', ''),
            'challenge_target': e.get('target', '') if e['id'][0] == 'C' else '',
            'challenge_outcome': e.get('outcome', ''),
            'incomplete': '; '.join(e['incomplete']),
            'notes': '; '.join(e.get('notes', ())),
            'line': e['line'], 'title': e['title'],
        })
    return out


SECTION = {'F': 'Findings', 'B': 'Blockers', 'Q': 'Questions', 'C': 'Challenges',
           'D': 'Bugs', 'R': 'Bugfixes', 'A': 'Decisions'}
ORDER = ['status', 'opened', 'category', 'type', 'target', 'would falsify', 'tried', 'found',
         'outcome', 'attestation', 'decided by', 'rationale', 'rejected', 'symptom', 'cause', 'fix', 'verified',
         'evidence', 'inference', 'why it matters',
         'confidence', 'links', 'next']


def _thread_path(name):
    path = os.path.join(HERE, name, 'LOG.md')
    if not os.path.exists(path):
        sys.exit(f'no such thread: {name}')
    return path


def add(argv):
    """Append an entry, allocating the next free id for its prefix. Refuses a malformed one."""
    draft = '--draft' in argv
    if draft:
        argv.remove('--draft')
    a = _parse_flags(argv, ['title', 'evidence', 'inference', 'confidence', 'links',
                            'next', 'why', 'opened', 'status', 'type', 'target',
                            'tried', 'found', 'outcome', 'wouldfalsify',
                            'attestation', 'category', 'detail', 'buildingonuntested',
                            'decidedby', 'rationale', 'rejected', 'symptom', 'cause',
                            'fix', 'verified'])
    if len(argv) < 2:
        sys.exit('usage: --add <thread> <F|B|Q> --title ... --evidence ... [...]')
    thread_name, kind = argv[0], argv[1].upper()
    if kind not in SECTION:
        sys.exit(f'kind must be one of {"/".join(SECTION)} (got {kind!r})')
    path = _thread_path(thread_name)
    _, entries, _, _, _ = parse(path)
    nxt = max([int(e['id'][2:]) for e in entries if e['id'][0] == kind] or [0]) + 1
    eid = f'{kind}-{nxt:03d}'

    body = {'status': a.get('status', 'adopted' if kind == 'A' else
                            'resolved' if kind == 'R' else 'open'),
            'opened': a.get('opened', dt.date.today().isoformat())}
    if kind == 'C':
        tgt = a.get('target', '').strip()
        if tgt and tgt not in {e['id'] for e in entries}:
            sys.exit(f'{thread_name}: no entry {tgt} to challenge')
        if a.get('type') and a['type'] not in CHALLENGE_TYPES:
            sys.exit(f"type must be one of {'/'.join(CHALLENGE_TYPES)} "
                     f"(got {a['type']!r})")
        if a.get('outcome') and a['outcome'] not in OUTCOMES:
            sys.exit(f"outcome must be one of {'/'.join(OUTCOMES)} "
                     f"(got {a['outcome']!r})")
    for k, v in (('category', a.get('category')),
                 ('type', a.get('type')), ('target', a.get('target')),
                 ('would falsify', a.get('wouldfalsify')),
                 ('tried', a.get('tried')), ('found', a.get('found')),
                 ('outcome', a.get('outcome')),
                 ('attestation', a.get('attestation')),
                 ('detail', a.get('detail')),
                 ('building-on-untested', a.get('buildingonuntested')),
                 ('decided by', a.get('decidedby')), ('rationale', a.get('rationale')),
                 ('rejected', a.get('rejected')), ('symptom', a.get('symptom')),
                 ('cause', a.get('cause')), ('fix', a.get('fix')),
                 ('verified', a.get('verified')),
                 ('evidence', a.get('evidence')), ('inference', a.get('inference')),
                 ('why it matters', a.get('why')), ('confidence', a.get('confidence')),
                 ('links', a.get('links')), ('next', a.get('next'))):
        if v:
            body[k] = v
    block = [f"### {eid} — {a.get('title', '(untitled)')}"]
    block += [f'- **{k}:** {body[k]}' for k in ORDER if k in body]

    before = open(path).read()
    lines = before.split('\n')
    head = f'## {SECTION[kind]}'
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == head)
    except StopIteration:
        sys.exit(f'{thread_name}: no "{head}" section to append to')
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith('## ') or lines[i].strip() == '---'), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    lines[end:end] = [''] + block
    open(path, 'w').write('\n'.join(lines))
    # The entry is judged before it is kept. Filing first and finding out at the next --check
    # is how most voided entries were made.
    meta, entries, changes, _, _ = parse(path)
    entries = resolve(entries, changes, meta)
    new = next(e for e in entries if e['id'] == eid)
    if new['incomplete'] and not draft:
        open(path, 'w').write(before)
        sys.exit(f'{thread_name}: not filed. ' + '; '.join(new['incomplete']) +
                 '. Fix it and add again, or --draft to file it as it is.')
    print(eid)
    for verb, tgt in new['acts']:
        old = next((e for e in entries if e['id'] == tgt), None)
        if verb in CLOSES and old and old['status'] in LIVE:
            _append_status(path, thread_name, f"| {body['opened']} | {tgt} | {old['status']} | "
                                              f"{CLOSES[verb]} | {eid} |")
            print(f'{tgt} -> {CLOSES[verb]}')


# what an entry's links say it did to another entry in the same thread
CLOSES = {'resolves': 'resolved', 'fixes': 'resolved', 'supersedes': 'superseded',
          'refutes': 'withdrawn'}


def _append_status(path, thread_name, row):
    lines = open(path).read().split('\n')
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == '## Status changes')
    except StopIteration:
        sys.exit(f'{thread_name}: no "## Status changes" section')
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith('## ') or lines[i].strip() == '---'), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    lines[end:end] = [row]
    open(path, 'w').write('\n'.join(lines))


def status(argv):
    """Append a row to a thread's Status changes table."""
    a = _parse_flags(argv, ['cause', 'date', 'from', 'reason', 'by', 'overturned'])
    if len(argv) < 3:
        sys.exit('usage: --status <thread> <id> <to> [--cause F-00X] [--date YYYY-MM-DD]')
    thread_name, eid, to = argv[0], argv[1], argv[2].lower()
    if to not in STATUSES:
        sys.exit(f"to must be one of {'/'.join(STATUSES)} (got {to!r})")
    path = _thread_path(thread_name)
    meta, entries, changes, _, _ = parse(path)
    entries = resolve(entries, changes, meta)
    cur = next((e for e in entries if e['id'] == eid), None)
    if cur is None:
        sys.exit(f'{thread_name}: no entry {eid}')
    cause = a.get('cause', '—')
    if to == 'voided':                  # a voiding says why
        if len(a.get('reason', '').strip()) < 10:
            sys.exit('voided needs --reason "<why>" (and --by <replacement id> if one exists)')
        if a.get('by') and a['by'] not in {x['id'] for t in _threads() for x in
                                           parse(os.path.join(HERE, t, 'LOG.md'))[1]}:
            sys.exit(f"--by {a['by']}: no such entry")
        cause = (f"{a['by']}: " if a.get('by') else '') + a['reason'].replace('|', '/')
        rests = sorted(cur.get('dependents', ()))
        if rests:
            print(f"resting on {eid}; point these at its replacement: {' '.join(rests)}")
    if to == 'withdrawn':
        misfiled = ('If the filing was the mistake (wrong thread, missing field, said more than '
                    'was known), use: voided --reason "<why>" [--by <replacement id>]')
        if cause == eid or cause not in {e['id'] for e in entries}:
            sys.exit('withdrawn means a sound claim was later overturned, so name the entry in '
                     f'this thread that overturned it with --cause. {misfiled}')
        if cur['body'].get('opened', '') == a.get('date', dt.date.today().isoformat()):
            if len(a.get('overturned', '').strip()) < 10:
                sys.exit(f'{eid} was filed the same day. {misfiled}. If something learned since '
                         'really did overturn it, add --overturned "<what>"')
            cause += ': ' + a['overturned'].replace('|', '/')
    row = (f"| {a.get('date', dt.date.today().isoformat())} | {eid} | "
           f"{a.get('from', cur['status'])} | {to} | {cause} |")
    _append_status(path, thread_name, row)
    print(f'{eid} -> {to}')


def detail(argv):
    """Create a detail file for one entry and print the pointer to paste in.

    A detail file is justified, never routine. If the reason does not fit in a
    sentence, the entry did not need one - compress it instead.
    """
    a = _parse_flags(argv, ['why', 'from'])
    if len(argv) < 2:
        sys.exit('usage: --detail <thread> <ID> --why "<one sentence>" '
                 '[--from <file to seed it with>]')
    thread_name, eid = argv[0], argv[1].upper()
    _thread_path(thread_name)
    why = (a.get('why') or '').strip()
    if len(why) < 12:
        sys.exit('--why is required: one sentence on why the compressed entry is '
                 'insufficient. If you cannot say, you do not need the file.')
    d = os.path.join(HERE, DETAIL_DIR, thread_name)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f'{eid}.md')
    if os.path.exists(path):
        sys.exit(f'{path} already exists')
    seed = ''
    if a.get('from') and os.path.exists(a['from']):
        seed = open(a['from']).read()
    open(path, 'w').write(
        f"# {eid} — detail\n\n"
        f"**Thread:** {thread_name} · **Entry:** {eid}\n\n"
        f"**Why this file exists:** {why}\n\n"
        f"> The entry in `{thread_name}/LOG.md` is the claim. This file is the long\n"
        f"> form and is read only when the entry alone will not do. Nothing here\n"
        f"> overrides the entry; if they disagree, the entry is wrong and should be\n"
        f"> superseded rather than patched here.\n\n---\n\n{seed}")
    rel = f'{DETAIL_DIR}/{thread_name}/{eid}.md'
    print(rel)
    print(f'\n  paste into {eid}:\n  - **detail:** {why} {rel}')


def _parse_flags(argv, names):
    """Pull --flag value pairs out of argv in place, leaving positionals."""
    out, i = {}, 0
    while i < len(argv):
        if argv[i].startswith('--') and argv[i][2:] in names:
            out[argv[i][2:]] = argv[i + 1] if i + 1 < len(argv) else ''
            del argv[i:i + 2]
        else:
            i += 1
    return out


def _threads():
    return sorted(d for d in os.listdir(HERE)
                  if os.path.isdir(os.path.join(HERE, d)) and not d.startswith('_')
                  and d not in SKIP
                  and os.path.exists(os.path.join(HERE, d, 'LOG.md')))


def main():
    threads = _threads()
    build_router(threads)
    build(threads)


def _live_entries():
    """Every live entry, with its thread, resolved exactly as build() resolves them."""
    out = []
    for t in _threads():
        meta, entries, changes, stops, _ = parse(os.path.join(HERE, t, 'LOG.md'))
        for e in resolve(entries, changes, meta):
            if e['status'] in LIVE:
                out.append((t, e))
    return out


def working_set():
    """The decision surface: what is open and waiting, in full, and nothing else.

    A session's first read used to be STATE.md whole, which is most of a context
    window and most of it closed history nobody was about to act on. This is the
    part that is actually actionable - open blockers, open bugs, open questions,
    and the standing constraints that say which roads are already closed. The rest
    of STATE.md is reference, read one category at a time when a decision needs it
    (--slice).
    """
    live = _live_entries()
    out = ['# Working set', '',
           f'Generated {dt.date.today().isoformat()}. Derived from the logs, like '
           '`STATE.md` — this is a view of it, not a sample of it.', '',
           'Everything open, in full. Findings, challenges and tombstones are **not** '
           'here: they are context, not decisions. When you take up one of these '
           'entries, read its category once with `python3 state.py --slice <category>` '
           'before acting — that is where the evidence behind it lives.', '']
    groups = [('B', 'Open blockers — do not re-derive these',
               lambda e: e['id'][0] == 'B' and e['status'] == 'open'),
              ('D', 'Open bugs — defects in the thing being built',
               lambda e: e['id'][0] == 'D' and e['status'] == 'open'),
              ('Q', 'Open questions — reserved for the user, surface them, do not decide them',
               lambda e: e['id'][0] == 'Q'),
              ('S', 'Standing constraints — terrain, never retry',
               lambda e: e['status'] == 'standing')]
    seen = 0
    for _, head, pred in groups:
        picked = sorted((p for p in live if pred(p[1])), key=lambda p: (p[0], p[1]['id']))
        if not picked:
            continue
        out += [f'## {head}', '']
        for t, e in picked:
            seen += 1
            out += render_entry(e, f'{t}/LOG.md')
    cats = sorted({e.get('category') for _, e in live if e.get('category')})
    out += ['## Categories you can open', '',
            'One `--slice` each. Read a category the first time a decision or blocker '
            'sends you into it, not before.', '']
    if cats:
        out += [f'- `{c}`' for c in cats]
    else:
        ts = _threads()
        out += ['No entry declares a category yet. Until they do, `--slice` also takes a',
                '**thread** name, which is the coarser version of the same read: '
                + (", ".join("`" + t + "`" for t in ts) if ts
                   else "no threads yet — create one from `_template/`.")]
    out += ['', f'{seen} open entr{"y" if seen == 1 else "ies"} · '
            f'{len(cats)} categor{"y" if len(cats) == 1 else "ies"}.']
    return '\n'.join(out).rstrip() + '\n'


def voided():
    """The audit view. Every voided entry, why, and its defects as filed."""
    out = ['# Voided entries (audit only - not project state)', '']
    n = 0
    for t in _threads():
        meta, entries, changes, _, _ = parse(os.path.join(HERE, t, 'LOG.md'))
        for e in resolve(entries, changes, meta):
            if e['status'] != 'voided':
                continue
            n += 1
            out.append(f"- **{e['id']}** `{t}/LOG.md:{e['line']}` voided {e['changed'] or '?'}: "
                       f"{e['cause'] or '(no reason)'}")
            for d in e.get('defects', []):
                out.append(f"  - as filed: {d}")
    out.insert(2, f'{n} voided.'); out.insert(3, '')
    print('\n'.join(out).rstrip())
    return 0


def slice_cat(argv):
    """Every live entry in one category, in full. The lossless half of the bargain:
    the first read is small because this one exists and costs one command."""
    if not argv:
        print('usage: state.py --slice <category>', file=sys.stderr)
        return 2
    want = argv[0].strip().lower()
    live = _live_entries()
    cats = sorted({e.get('category') for _, e in live if e.get('category')})
    picked = [(t, e) for t, e in live if (e.get('category') or '') == want]
    kind = 'Category'
    if not picked:
        # a project whose entries predate the category facet still needs the second
        # read to work, so a thread name is accepted as the coarser slice.
        picked = [(t, e) for t, e in live if t.lower() == want]
        kind = 'Thread'
    if not picked:
        print(f'no live entries in category or thread {want!r}. categories: '
              f'{", ".join(cats) or "(none declared)"} · threads: '
              f'{", ".join(_threads())}', file=sys.stderr)
        return 1
    out = [f'# {kind} — {want}', '',
           f'{len(picked)} live entries. Derived from the logs; read in place of the '
           f'matching part of `STATE.md`.', '']
    for t, e in sorted(picked, key=lambda p: (TIER_ORDER.get(p[1]['status'], 9),
                                              p[0], p[1]['id'])):
        out += render_entry(e, f'{t}/LOG.md')
    print('\n'.join(out).rstrip())
    return 0


def _status_rows(path):
    """(index, date, id, from, to, cause) for each row of the Status changes table,
    with the line number, read straight off the file rather than through parse()."""
    L = open(path).read().split('\n')
    try:
        s = next(i for i, l in enumerate(L) if l.strip() == '## Status changes')
    except StopIteration:
        return L, None, []
    head = next((i for i in range(s, len(L)) if L[i].startswith('|---')), None)
    if head is None:
        return L, None, []
    rows, i = [], head + 1
    while i < len(L) and L[i].startswith('|'):
        cells = [c.strip() for c in L[i].split('|')[1:-1]]
        rows.append((i, cells))
        i += 1
    return L, head, rows


def _row_order(threads):
    """Effective status is the LAST row naming an entry, in file order. A hand-written
    row placed above an older one therefore loses silently - it cost a pass on
    2026-09-20 (bugs D-019). Sorting here would change how existing logs resolve, so
    the ambiguous case is refused instead and `--repair` fixes it.
    """
    problems = []
    for t in threads:
        path = os.path.join(HERE, t, 'LOG.md')
        _, _, rows = _status_rows(path)
        seen = {}
        for n, c in rows:
            if len(c) < 4 or not DATE_RE.match(c[0]):
                continue
            prev = seen.get(c[1])
            if prev and prev[1] > c[0]:
                problems.append(f'{t}/LOG.md:{n + 1}: status rows for {c[1]} are out of '
                                f'date order ({prev[1]} at line {prev[0] + 1} sits above '
                                f'{c[0]}) - the lower row wins, so the later one is being '
                                f'ignored. Run: python3 state.py --repair')
            seen[c[1]] = (n, c[0])
    return problems


def repair(argv):
    """Fix mechanically-fixable malformation. Reports by default; --apply writes.

    It only ever moves or adds things whose correct value is not a judgement: the
    order of status rows, and a missing category. It never edits evidence, inference,
    a status value or a date, because a wrong one of those is a claim about what
    happened and only the author knows it.
    """
    apply = '--apply' in argv
    threads = _threads()
    planned, refused = [], []
    for t in threads:
        path = os.path.join(HERE, t, 'LOG.md')
        L, head, rows = _status_rows(path)
        # 1. status rows out of date order - stable sort, ties keep file order
        keyed = [(c[0], i, n, c) for i, (n, c) in enumerate(rows)
                 if len(c) >= 4 and DATE_RE.match(c[0])]
        bad_dates = [(n, c) for n, c in rows if not (len(c) >= 4 and DATE_RE.match(c[0]))]
        order = sorted(keyed, key=lambda x: (x[0], x[1]))
        if [x[1] for x in order] != list(range(len(keyed))):
            planned.append(f'{t}/LOG.md: reorder {len(keyed)} status rows by date '
                           f'(ties keep their current order)')
            if apply:
                lines = [L[n] for _, _, n, _ in order]
                for (n, _), new in zip([(n, c) for n, c in rows if
                                        len(c) >= 4 and DATE_RE.match(c[0])], lines):
                    L[n] = new
                open(path, 'w').write('\n'.join(L))
        for n, c in bad_dates:
            refused.append(f'{t}/LOG.md:{n + 1}: row is malformed and cannot be repaired '
                           f'mechanically - fix it by hand: {"|".join(c)[:60]}')
        # 2. a missing category, on an entry that must have one
        meta, entries, changes, _, _ = parse(path)
        entries = resolve(entries, changes, meta)
        add_cat = [e for e in entries if not e['body'].get('category', '').strip()]
        if add_cat:
            planned.append(f'{t}/LOG.md: add "category: {UNCATEGORIZED}" to '
                           f'{len(add_cat)} entries ({", ".join(e["id"] for e in add_cat)})')
            if apply:
                L = open(path).read().split('\n')
                for e in sorted(add_cat, key=lambda x: -x['line']):
                    i = e['line'] - 1
                    j = i + 1
                    while j < len(L) and not L[j].startswith('- **opened:**'):
                        j += 1
                    if j < len(L):
                        L.insert(j + 1, f'- **category:** {UNCATEGORIZED}')
                open(path, 'w').write('\n'.join(L))
    for x in planned:
        print(('FIXED ' if apply else 'WOULD FIX ') + x)
    for x in refused:
        print('BY HAND ' + x)
    if not planned and not refused:
        print('nothing to repair.')
    elif not apply and planned:
        print('\nNothing was written. Re-run with --apply, then: python3 state.py')
    return 0


def _category_overlap(declared):
    """A category belongs to exactly one thread.

    This is the boundary rule with teeth. One thread spent four passes answering
    another thread's question because nothing said which thread owned the topic - the
    entries were legitimate and simply landed in the wrong log. A
    category declared in two headers means two threads claim one topic, and the next
    session will write into whichever it has open.
    """
    problems, owner = [], {}
    for t in sorted(declared):
        for c in sorted(declared[t]):
            if c in RESERVED_CATS:
                continue
            if c in owner:
                problems.append(f'category {c!r} is declared by both {owner[c]} and {t} - '
                                f'a topic belongs to one thread. Rename one, or move the '
                                f'entries and relocate them')
            else:
                owner[c] = t
    return problems


def _boundary_drift(alltents, floor=5):
    """Advisory: live entries in one thread citing another thread again and again.

    Not a violation - stages cite each other by design. It is the shape that preceded the
    merge, so it is worth seeing before it becomes four passes of work in the wrong log.
    """
    notes, pairs = [], collections.Counter()
    for t, entries in alltents.items():
        for e in entries:
            if e['status'] not in LIVE:
                continue
            text = ' '.join(str(v) for v in e['body'].values())
            for other in alltents:
                if other != t and re.search(re.escape(other) + r'[ /`]*[FBQCDRA]-\d{3}', text):
                    pairs[(t, other)] += 1
    for (t, other), n in sorted(pairs.items()):
        if n >= floor:
            notes.append(f'{t}/LOG.md: {n} live entries cite {other} - check the boundary '
                         f'between them; a topic that keeps being answered here belongs here')
    return notes


def _bug_drift(bugreg):
    """A bug lives in bugs/LOG.md and nowhere else. A D or R entry in any other thread
    fails unless its status there is `relocated`, which is how the pre-2026-09-20
    duplicates were retired without editing them.
    """
    problems = []
    ledger = bugreg.get(BUG_LOG)
    for t, ids in bugreg.items():
        if t == BUG_LOG:
            continue
        for eid, st in sorted(ids.items()):
            if st in CLOSED_MOVES:
                continue
            where = (f'{BUG_LOG}/LOG.md' if ledger is not None
                     else f'{BUG_LOG}/LOG.md (create it from _bug-template)')
            problems.append(f'{t}: {eid} is a bug entry outside the bug register - file it '
                            f'in {where} only, and cite it from the thread as '
                            f'`{BUG_LOG} {eid}`')
    return problems


def _is_template():
    """The template root is the tool's own deployment: it holds `deploy/`, which no
    project copy does. Tool categories are legitimate there and nowhere else."""
    return os.path.isdir(os.path.join(HERE, 'deploy'))


def _tool_drift(t, meta, entries):
    """Entries about the research tool belong in the template, not a project thread."""
    if t == TOOL_THREAD or _is_template():
        return []
    probs = []
    declared = {c.strip().lower() for c in
                re.split(r'[,;]', meta.get(CATEGORY_HEADER, '')) if c.strip()}
    for c in sorted(declared & TOOL_CATEGORIES):
        probs.append(f'{t}/LOG.md: declares tool category "{c}" - entries about the '
                     f'research tool go in the tool\'s upstream {TOOL_THREAD} thread')
    for e in entries:
        c = e['body'].get('category', '').strip().lower()
        if c in TOOL_CATEGORIES and e['status'] not in CLOSED_MOVES:
            probs.append(f"{t}/LOG.md:{e['line']}: {e['id']} is category \"{c}\" - move "
                         f'it to {TOOL_THREAD} and record it here as relocated')
    return probs


def _detail_drift(threads_entries):
    """A detail file must be cited by an entry and must have a body."""
    probs, cited = [], set()
    for t, entries in threads_entries.items():
        for e in entries:
            m = re.search(r'([\w./-]+\.md)', e['body'].get('detail', ''))
            if m:
                cited.add(os.path.normpath(m.group(1)))
    root = os.path.join(HERE, DETAIL_DIR)
    if not os.path.isdir(root):
        return probs
    for dp, _, fs in os.walk(root):
        for f in fs:
            if not f.endswith('.md'):
                continue
            rel = os.path.normpath(os.path.relpath(os.path.join(dp, f), HERE))
            if rel not in cited:
                probs.append(f'{rel}: no entry cites this detail file - cite it or move it '
                             f'to _to_delete/')
            text = open(os.path.join(dp, f)).read()
            # a --detail stub puts its boilerplate above a rule; a hand-written file
            # has only its title line to discount
            body = (text.split('\n---\n', 1)[1] if '\n---\n' in text
                    else text.split('\n', 1)[1] if '\n' in text else '')
            if not body.strip():
                probs.append(f'{rel}: detail file has no body past its header')
    return probs


# ---------------------------------------------------------------------------
# ROUTER.md — the map. STATE.md is the territory.
#
# STATE.md prints every live entry in full and grows with every finding written,
# because a finding leaves it only by being overturned.
# That made the working context a file no session could read in one call, and
# two of four cold starts sampled it instead of reading it. The router is the
# answer: every entry as one line - id, tier, where it lives, what it rests on,
# what rests on it - so a session gets the whole shape cheaply and then reads
# the few entries it will actually act on, by line number.
#
# It is generated from the same parse, so it cannot disagree with STATE.md.
# The one-line summary is the entry's own heading, written by the session that
# had the evidence in hand. Nothing here is authored twice.
# ---------------------------------------------------------------------------

def _cites_map(entries):
    """Invert the dependents index: who does THIS entry lean on."""
    out = {e['id']: set() for e in entries}
    for e in entries:
        for d in e.get('dependents', ()):
            if d in out:
                out[d].add(e['id'])
    return out


def _rrow(e, thread, cites, width=96):
    t = e['title'].replace('|', '\\|')
    if len(t) > width:
        t = t[:width - 1].rstrip() + '…'
    rests = ' '.join(sorted(cites.get(e['id'], ()))) or '—'
    holds = ' '.join(sorted(e.get('dependents', ()))) or '—'
    # read cost: what opening this entry in full will spend, so a session can
    # budget before it opens anything
    cost = sum(len(v) for v in e['body'].values())
    cost = f'{cost/1000:.1f}k' if cost >= 1000 else str(cost)
    cat = (e.get('category') or '—')[:14]
    det = ' 📄' if e['body'].get('detail') else ''
    return (f"| `{e['id']}` | {thread} | {cat} | {cost} | {e['line']} | {t}{det} | "
            f"{rests} | {holds} |")


RHEAD = ('| id | thread | cat | cost | line | what it says | rests on | holds up |\n'
         '|---|---|---|---:|---:|---|---|---|')


def build_router(threads, write=True):
    out = [
        '# Research — router', '',
        '**Derived file. Do not edit.** Regenerated with `STATE.md` by `python3 state.py`.',
        '', f'Generated {dt.date.today().isoformat()} from {len(threads)} thread'
        f'{"" if len(threads) == 1 else "s"}.', '',
        '## What this is', '',
        'Every entry in the project as one line: its id, where it lives, what it rests on,',
        'and what rests on it. It is the map. `STATE.md` is the same entries in full and is',
        'far larger.', '',
        'Read order and method: `START-HERE.md`. It is the only place they are written.', '',
        '**A one-line summary is not evidence.** Do not act on a row. Act on the entry the',
        'row points at. The line exists so you know which entries are worth the read.', '',
        'Ids are numbered per thread, so `B-004` exists in more than one. The thread',
        'column is part of the address; a bare id is not.', '',
        '`STATE.md` remains the fuller context when you want many live entries at once, and',
        'carries the evidence, inference, confidence and next step this file omits.', '',
        '---', '']

    live_rows, tomb, advis, questions = [], [], [], []
    blockers, bugs, standing, findings, decisions = [], [], [], [], []
    for t in threads:
        meta, entries, changes, _, _ = parse(os.path.join(HERE, t, 'LOG.md'))
        entries = [e for e in resolve(entries, changes, meta) if e['status'] != 'voided']
        cites = _cites_map(entries)
        for e in entries:
            k = e['id'][0]
            if k in 'CR':
                continue
            if e['status'] not in LIVE:
                tomb.append((t, e))
                continue
            row = _rrow(e, t, cites)
            if k == 'B' and e['status'] == 'standing':
                standing.append(row)
            elif k == 'B':
                blockers.append((len(e.get('dependents', ())), row))
            elif k == 'D':
                bugs.append(row)
            elif k == 'Q':
                questions.append(row)
            elif k == 'A':
                decisions.append(row)
            elif k == 'F':
                findings.append((TIER_ORDER.get(e['status'], 9),
                                 -int(e['id'][2:]), e['status'], row))
            for n in e.get('notes', ()):
                advis.append(f"- `{e['id']}` {t} — {n}")

    if blockers:
        out += ['## Open blockers — the queue', '',
                'Ordered by **exposure**: how many live entries cite each one, so how much is',
                'affected if it turns out to be wrong. That is not the same as the critical',
                'path. A pass that thinks hard about a blocker and writes several entries',
                'about it raises that blocker up this list without any work having come to',
                'rest on it (B-024). Read the top of the list as "most cited", and decide the',
                'critical path from the entries themselves.', '', RHEAD]
        out += [r for _, r in sorted(blockers, key=lambda x: -x[0])] + ['']
    if questions:
        out += ['## Open questions — reserved for the user', '',
                'These are not yours to answer. Surface them; do not decide them.',
                '', RHEAD] + questions + ['']
    if bugs:
        out += ['## Open bugs — defects in the thing being built', '',
                'A bug does not stop the work and may sit here indefinitely.',
                '', RHEAD] + bugs + ['']
    if decisions:
        out += ['## Decisions in force — prescribed, not derived', '',
                'True because someone decided them. Read as constraints; change one only by',
                'a new decision that supersedes it.', '', RHEAD] + decisions + ['']
    if standing:
        out += ['## Standing constraints — terrain, never retry', '', RHEAD] + standing + ['']
    if findings:
        out += ['## Findings, by trust then newest', '',
                '`provisional` means recorded and untested — read it as unproven.',
                '`unfalsified` and `load-bearing` mean attempts were made to break it and',
                'failed. `attested` rests on an external document rather than on reasoning.',
                '']
        cur = None
        for tier, _, st, row in sorted(findings):
            if st != cur:
                out += ['', f'### {st}', '', RHEAD]
                cur = st
            out.append(row)
        out += ['']
    if tomb:
        out += ['## Closed — do not reopen, do not re-derive', '',
                'Resolved, superseded and withdrawn entries. They are here so a next step',
                'written months ago can be checked against what has happened since.', '',
                '| id | thread | status | what it said |', '|---|---|---|---|']
        for t, e in sorted(tomb, key=lambda x: (x[0], x[1]['id'])):
            ttl = e['title'].replace('|', '\\|')
            out.append(f"| `{e['id']}` | {t} | {e['status']} | "
                       f"{ttl[:95] + '…' if len(ttl) > 96 else ttl} |")
        out += ['']
    if advis:
        out += ['## Advisories — what the checker noticed', '',
                'None of these fail a build. Each is a place where the record and the',
                'protocol have drifted apart and nobody has looked.', ''] + advis + ['']

    text = '\n'.join(out).rstrip() + '\n'
    if write:
        open(os.path.join(HERE, 'ROUTER.md'), 'w').write(text)
    return text


def build(threads, write=True):
    out = [
        '# Research — state', '',
        '**Derived file. Do not edit.** Regenerate with `python3 state.py` from `research/`.',
        'The logs are the fact; this is the view. If something here reads wrong, the log is',
        'wrong — fix it there and re-run.', '',
        f'Generated {dt.date.today().isoformat()} from {len(threads)} thread'
        f'{"" if len(threads) == 1 else "s"}.', '',
        '## How to use this file', '',
        'This file carries the **complete record of everything still open**, evidence included.',
        'Closed, resolved and superseded entries appear only as one-line tombstones — that is',
        'deliberate, so a long-running thread does not feed you a log full of stale claims.', '',
        'Read order and method: `START-HERE.md`. It is the only place they are written.', '',
        '---', '']


    tot = {'F': 0, 'B': 0, 'Q': 0}
    rows, detail, facts = [], [], []
    bugreg = {}
    for t in threads:
        rel = f'{t}/LOG.md'
        meta, entries, changes, stops, _ = parse(os.path.join(HERE, t, 'LOG.md'))
        entries = [e for e in resolve(entries, changes, meta) if e['status'] != 'voided']
        facts += rows_for(t, entries)
        live = [e for e in entries if e['status'] in LIVE]
        openb = [e for e in live if e['id'][0] == 'B' and e['status'] == 'open']
        openq = [e for e in live if e['id'][0] == 'Q']
        openbug = [e for e in live if e['id'][0] == 'D' and e['status'] == 'open']
        standing = [e for e in live if e['status'] == 'standing']
        findings = [e for e in live if e['id'][0] == 'F']
        chals = [e for e in entries if e['id'][0] == 'C']
        trusted = [e for e in live if e['status'] in TRUSTED]
        unchallenged = sorted((e for e in live if e['id'][0] in 'FB'
                               and len(e['dependents']) >= DEPENDED_ON
                               and e['status'] not in TRUSTED),
                              key=lambda x: -len(x['dependents']))
        dead = [e for e in entries if e['status'] not in LIVE]
        bad = [e for e in entries if e['incomplete']]
        for e in entries:
            tot[e['id'][0]] = tot.get(e['id'][0], 0) + 1
        nxt = {k: max([int(e['id'][2:]) for e in entries if e['id'][0] == k] or [0]) + 1
               for k in 'FBQD'}
        bugreg[t] = {e['id']: e['status'] for e in entries if e['id'][0] in 'DR'}
        rows.append(f"| [{t}]({rel}) | {meta.get('status','?')} | {len(findings)} | "
                    f"{len(openb)} | {len(openbug)} | {len(openq)} | {len(trusted)} | "
                    f"{len(chals)} | {len(standing)} | {len(dead)} | "
                    f"{esc(meta.get('last worked','?'))} | "
                    f"{'clear' if not bad else str(len(bad)) + ' incomplete'} |")

        detail += [f'## {t}', '']
        for label in ('Question', 'End state', 'Named failure states', 'Benchmark', 'Budget'):
            v = meta.get(label.lower())
            if v or label in ('Question', 'End state', 'Budget'):
                detail += [f"**{label}:** {v or '—'}", '']
        detail += [f"**Source:** `{rel}` · **next free ids:** "
                   f"F-{nxt['F']:03d}, B-{nxt['B']:03d}, Q-{nxt['Q']:03d}"
                   + (f", D-{nxt['D']:03d}" if t == BUG_LOG else ''), '']

        if openb:
            detail += ['### Open blockers — do not re-derive these', '']
            for e in sorted(openb, key=lambda x: x['id']):
                detail += render_entry(e, rel)
        if openbug:
            detail += ['### Open bugs — defects in the thing being built', '',
                       'A bug is not a blocker. It does not stop the work and it may sit '
                       'here indefinitely. It closes only when a bugfix lands, and the '
                       'same pass closes both. The bug register is the only place a bug is '
                       'recorded.', '']
            for e in sorted(openbug, key=lambda x: x['id']):
                detail += render_entry(e, rel)
        if standing:
            detail += ['### Standing constraints — terrain, never retry', '']
            for e in sorted(standing, key=lambda x: x['id']):
                detail += render_entry(e, rel)
        if findings:
            detail += ['### Current findings', '',
                       'Ranked by trust. `provisional` means recorded and untested — most '
                       'entries live here and should be read as unproven. `unfalsified` '
                       'and `load-bearing` mean attempts were made to break it and '
                       'failed, which is not the same as true. `attested` rests on an '
                       'external document rather than on reasoning. A `*` marks an '
                       'intrinsic attempt, which never promotes on its own.', '']
            # the header says ranked by trust, so rank by trust. Within a tier the
            # newest first: a long thread's most current findings were arriving at
            # the bottom of a 47-entry list, which is how a cold session missed that
            # a key finding already existed.
            for e in sorted(findings, key=lambda x: (TIER_ORDER.get(x['status'], 9),
                                                     -int(x['id'][2:]))):
                detail += render_entry(e, rel)
        if openq:
            detail += ['### Open questions', '']
            for e in sorted(openq, key=lambda x: x['id']):
                detail += render_entry(e, rel)
        if unchallenged:
            detail += ['### Depended on but never attacked — attack these first', '',
                       'Other entries rest on these and nobody has tried to break them. '
                       'They are unproven, whatever they read like.', '']
            detail += [f"- **{e['id']}** ({len(e['dependents'])} dependents, "
                       f"{e['status']}) — {e['title']}" for e in unchallenged]
            detail.append('')
        if chals:
            held = [c for c in chals if c['outcome'] == 'held']
            broke = [c for c in chals if c['outcome'] == 'broke']
            rate = f'{len(held)}/{len(chals)} survived'
            warn = ('  ⚠ nothing has ever been falsified here, which is what an '
                    'underpowered test set looks like'
                    if chals and len(held) == len(chals) and len(chals) > 1 else '')
            detail += ['### Challenges', '',
                       f'{len(chals)} falsification attempts · {rate} · {len(broke)} '
                       f'falsified their target. An outcome describes what happened to '
                       f'the TARGET, never to the attempt.{warn}', '',
                       '| id | means | grounded | target | outcome | would have falsified it |',
                       '|---|---|---|---|---|---|']
            for c in sorted(chals, key=lambda x: x['id']):
                detail.append(
                    f"| {c['id']} | {c['ctype']} | "
                    f"{'yes' if c['ctype'] in GROUNDED_TYPES else 'no'} | {c['target']} | "
                    f"{OUTCOME_READS.get(c['outcome'], c['outcome'])} | "
                    f"{esc(c['body'].get('would falsify', ''))[:90]} |")
            detail.append('')
        if dead:
            detail += ['### Closed — tombstones', '',
                       'Detail withheld on purpose. Open the log at the cited line only if you',
                       'have a specific reason to revisit one.', '',
                       '| id | status | caused by | line | title |',
                       '|---|---|---|---|---|']
            for e in sorted(dead, key=lambda x: x['id']):
                detail.append(f"| {e['id']} | {e['status']} | {esc(e['cause']) or '—'} | "
                              f"{e['line']} | {esc(e['title'])} |")
            detail.append('')
        if bad:
            detail += ['### Entry health — fix before the next pass', '']
            detail += [f"- **{e['id']}** (`{rel}:{e['line']}`) — {', '.join(e['incomplete'])}"
                       for e in sorted(bad, key=lambda x: x['id'])]
            detail.append('')
        if stops:
            l = stops[-1] + [''] * 6
            detail += [f"### Last stop", '',
                       f"{l[0]} · trigger **{l[1]}** · {l[2]} passes", '',
                       f"- **established:** {l[3]}", f"- **theory:** {l[4]}",
                       f"- **would unblock:** {l[5]}", '']
        detail += ['---', '']

    drift = _bug_drift(bugreg)
    if drift:
        out += ['> **Bug ledger drift.** The thread copy and the bug log disagree. '
                'Fix the logs, not this file.', '']
        out += [f'> - {d}' for d in drift] + ['']

    out += ['| Thread | Status | F | open B | open D | open Q | trusted | chal | standing '
            '| closed | Last worked | Entry health |',
            '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|'] + rows + ['']
    out += [f"**Totals across threads:** {tot.get('F',0)} findings · {tot.get('B',0)} blockers · "
            f"{tot.get('Q',0)} questions.", '', '---', ''] + detail
    text = '\n'.join(out).rstrip() + '\n'
    if write:
        open(os.path.join(HERE, 'STATE.md'), 'w').write(text)
        with open(os.path.join(HERE, 'entries.csv'), 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=ROW_COLS)
            w.writeheader(); w.writerows(facts)
        print(f'wrote ROUTER.md, STATE.md and entries.csv — {len(threads)} thread(s), '
              f'{len(facts)} entr{"y" if len(facts) == 1 else "ies"}')
    return text


if __name__ == '__main__':
    argv = sys.argv[1:]
    if '--version' in argv:
        print(VERSION); sys.exit(0)
    if '--check' in argv:
        sys.exit(check())
    if '--open' in argv:
        print(working_set()); sys.exit(0)
    if '--repair' in argv:
        argv.remove('--repair'); sys.exit(repair(argv))
    if '--voided' in argv:
        sys.exit(voided())
    if '--slice' in argv:
        argv.remove('--slice'); sys.exit(slice_cat(argv))
    if '--detail' in argv:
        argv.remove('--detail'); detail(argv)
    elif '--add' in argv:
        argv.remove('--add'); add(argv)
    elif '--status' in argv:
        argv.remove('--status'); status(argv)
    else:
        main()
