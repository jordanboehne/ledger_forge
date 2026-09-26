# generated_files/

**Everything a pass produces that is not a log entry lives here.** Probe scripts, captured
responses, extracts, plots, scratch CSVs, backups. One subfolder per thread, named for the
thread:

```
generated_files/
├── <thread-name>/        artifacts belonging to that thread's investigation
└── (no _retired/)        superseded or orphaned files go to research/_to_delete/
```

## Why

A thread folder holds `LOG.md` and nothing else. The log is authority; an artifact is evidence
the log points at. Keeping them apart means a reader listing a thread sees one file and knows
exactly what to open, and a reader listing the root sees the working context rather than a
drift of probe output from six sessions ago.

It also makes the sprawl visible. A `generated_files/` that has grown to hundreds of files is
information — either the work is producing a lot, or nothing is ever cleaned up. Buried among
the logs, that signal is invisible.

## The rule

- **A log entry that cites an artifact cites its path here**, e.g.
  `generated_files/api-probe/response_sample_2026-09-16.csv`.
- **The two derived views stay at the root.** `STATE.md` and `entries.csv` are read every pass
  and are the working context, not artifacts. They are generated, and they do not live here.
- **Code that becomes permanent leaves.** A probe script written for one investigation belongs
  here. A script the project will run on a cadence belongs in the project's own code folder,
  and the log entry says where it went.
- **Nothing here is authority.** If an artifact and a log entry disagree, the log is the record
  of what was observed and the artifact is a file that may have been regenerated since.
