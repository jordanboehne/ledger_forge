#!/bin/sh
# Deploy the research bucket into a project.
#
#   ./install.sh /path/to/project            -> /path/to/project/research
#   ./install.sh /path/to/project notes      -> /path/to/project/notes
#
# Copies deploy/ and nothing else. The tool's development bug register, its generated
# views, the repo-facing README, INSTALL.md and this script stay in the template root:
# a project has no use for any of them, and a project that never receives them cannot
# grow a dependency on them.
set -e
SRC=$(cd "$(dirname "$0")" && pwd)
[ -n "$1" ] || { echo "usage: $0 <project-dir> [folder-name]" >&2; exit 2; }
DEST="$1/${2:-research}"
[ -e "$DEST" ] && { echo "refusing to overwrite $DEST" >&2; exit 1; }

# deploy/ IS the deployment. Everything a project gets lives there and nothing else
# is copied, so what ships is enforced by the layout rather than by this file staying
# in step with it. This installer, INSTALL.md and
# the README sit in the root and cannot reach a project by accident.
#
# ROUTER.md, STATE.md and entries.csv ship as TEMPLATES, not as generated output. Each
# says plainly that it has never been generated and describes what belongs in it. They
# are here so the files START-HERE.md names exist from the first minute: a START-HERE
# that points at a file which is not there teaches a reader to improvise, and a reader
# who improvises reads a log. state.py fills them in; it does not create them.
[ -d "$SRC/deploy" ] || { echo "no deploy/ in $SRC" >&2; exit 1; }
mkdir -p "$DEST"
cp -R "$SRC/deploy/." "$DEST/"
# every deployment gets a defect register from the start. A bug filed only in a
# thread dies with the thread, and bugs outlive the questions that found them.
mkdir -p "$DEST/bugs"
sed "s/{project}/$(basename "$1")/" "$SRC/deploy/_bug-template/LOG.md" > "$DEST/bugs/LOG.md"

cd "$DEST"
python3 tests/test_state.py >/dev/null 2>&1 || { echo "tests failed - not deploying" >&2; exit 1; }
python3 state.py
# The placeholders copied above are now filled in. Check that they were: the templates
# carry the words "never been generated", and a filled file cannot. If that line is
# still there, state.py did not run and the folder would ship with a reader-facing
# notice instead of its state. That is recoverable by hand but it should not pass here.
for f in ROUTER.md STATE.md; do
  [ -f "$f" ] || { echo "$f missing after state.py - not deploying" >&2; exit 1; }
  if grep -q "never been generated" "$f"; then
    echo "$f was not filled in by state.py - not deploying" >&2; exit 1
  fi
done

cat <<MSG

Installed to $DEST

  1. the defect register is already at $(basename "$DEST")/bugs/LOG.md - bugs go there
     AND in the thread that found them, same id, same status rows
  2. start a thread:   cp -r "$DEST/_template" "$DEST/<thread-name>"
     then fill the header: question, end state, named failure states, benchmark,
     budget, and 3-8 categories - one topic per entry, and a category belongs to
     exactly one thread
  3. install the skills: the protocol, for working a pass -
       mkdir -p "$1/.claude/skills/research-log" &&
       cp "$DEST/skill/SKILL.md" "$1/.claude/skills/research-log/"
     and the ignition skill, for a session's first minute - install skill/IGNITION.md
     as an account or project skill named research-ignition. A chat then starts with
     /research-ignition <folder> and reads in the right order without being told.
  4. tell the project's entry document that research lives in $(basename "$DEST")/,
     and that $(basename "$DEST")/START-HERE.md is the way in - it is the only
     place the read order and the method are written. Do not restate the order
     anywhere else, and do not point anyone at a handoff document; a copy and a
     hand-maintained summary both go stale the moment a pass runs
  5. every pass ends with: python3 state.py && python3 state.py --check
     --check also prints NOTE lines - every advisory it found, including findings
     that earned a trust tier and were never given one. They never fail a build
     and they are not noise. If it fails on something mechanical, run
     python3 state.py --repair, then --repair --apply
MSG
