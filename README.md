# Git Range Notes

Git Range Notes turns a Git revision range into Markdown release notes or JSON.
It uses Python 3.10+ and Git and runs without installing Python packages.

```sh
python3 /path/to/git_range_notes.py v1.0.0..HEAD --repo /path/to/repository
```

Use any Git revision range. Without one, the command reads the history
reachable from `HEAD`. Merge commits are skipped.

Use `--since-tag` in place of a range to start after the closest tag on
the first-parent history of `HEAD`. Supply an explicit range for a first
release or a clone with missing tags.

For a component release, repeat `--path` to include commits touching any
of the supplied Git pathspecs. Paths are relative to the selected directory.

```sh
python3 git_range_notes.py --since-tag --repo ../monorepo --path packages/cli --path shared/
```

Markdown groups features, fixes, performance changes, reverts, and docs.
It puts breaking changes first. Both `!` in a conventional subject and
`BREAKING CHANGE` or `BREAKING-CHANGE` in the final footer block mark a
commit as breaking.

Use `--format json` to get one entry per commit in Git log order. Each entry
includes the full SHA, type, scope, summary, and breaking-change metadata.
Use `--title "Version 1.1.0"` to set the heading in Markdown output.
