# The skill

`SKILL.md` makes an agent open `START-HERE.md`, which holds the protocol. It restates none of it.

**Install** — copy it where your agent runtime looks for skills, e.g.:

```
mkdir -p <project>/.claude/skills/research-log
cp research/skill/SKILL.md <project>/.claude/skills/research-log/SKILL.md
```

The frontmatter `description` is what decides when it triggers, so keep it specific to this
folder's shape (a `research/` directory containing `state.py`). Loosen it and it will fire on
unrelated work.

**A skill does not enforce anything.** It is instructions loaded into context — it makes the
protocol *reliably invoked*, which is most of the practical benefit, but an agent can still
ignore it. The only thing in this system that can actually fail a pass is:

```
python3 state.py --check
```

It exits nonzero on a violation. To make the protocol enforced rather than instructed, gate
something on it — a pre-commit hook, a CI step, or your agent runtime's post-tool hook:

```sh
#!/bin/sh
# .git/hooks/pre-commit
python3 research/state.py --check || exit 1
```

Skill for invocation, `--check` for enforcement. They do different jobs and you want both.
