# Git Range Notes

Git Range Notes turns a Git revision range into Markdown release notes or JSON.
It uses Python 3.10+ and Git and runs without installing Python packages.

## Quick start

```sh
git clone https://github.com/Kcorb95/git-range-notes.git
cd git-range-notes
python3 git_range_notes.py HEAD~3..HEAD --title "Recent changes"
```

Pass `--repo` to read a different checkout.

```sh
python3 git_range_notes.py v1.0.0..HEAD --repo ../project --title "Version 1.1.0"
```

## Install the command

From a checkout, install the CLI in a virtual environment if you prefer
using it as a command.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/git-range-notes --repo ../project --since-tag
```

The build uses setuptools. The installed command has no Python runtime dependencies.

## Release ranges

The default range includes the history reachable from `HEAD`. Use
`--since-tag` in place of a range to start after the closest tag on the
first-parent history of `HEAD`. Supply an explicit range for a first
release or a clone with missing tags. Merge commits are skipped, and
individual commits brought in by a merge can still appear.

Use `--first-parent` to follow the mainline and skip individual commits
on merged branches. Combine it with `--include-merges` for a summary
that uses merge commit titles. `--include-merges` also works with the
default full history.

Use `--since YYYY-MM-DD` or `--until YYYY-MM-DD` to filter by committer
date. The dates are inclusive and use UTC. `--since` requires Git 2.37+
for its history traversal.

For a component release, repeat `--path` to include commits touching any
of the supplied Git pathspecs. Paths are relative to the selected directory.
Pair `--since-tag` with `--tag-pattern` to select a component's release
tags. Quote the pattern so Git can match it.

```sh
python3 git_range_notes.py --since-tag --tag-pattern 'cli-v*' --repo ../monorepo --path packages/cli --path shared/
```

Repeat `--type` to select commit types such as `feat`, `fix`, or `docs`.
Use `other` for uncategorized commits. Use `--breaking-only` to keep
breaking changes. These filters also work together and apply to Markdown
and JSON output.

Repeat `--scope` to keep changes for any named Conventional Commits
scope. Unscoped commits are skipped when a scope is selected. Repeat
`--exclude-type` to omit commit types even when `--type` selects them.
Type and scope matching are case-insensitive.

## Output

Markdown groups features, fixes, performance changes, reverts, and docs.
Other messages appear under **Other changes**. Both `!` in a
[Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/)
subject and
`BREAKING CHANGE` or `BREAKING-CHANGE` in the final footer block mark a
commit as breaking. Indent a continuation paragraph to keep it with the
footer after a blank line. Breaking changes appear first.

Use `--github-repo owner/project` to link commit IDs to GitHub when you
paste Markdown into a release description. The command uses the supplied
repository name and makes no GitHub requests.

Use `--format json` to get an array of entries in Git log order.

```json
[
  {
    "sha": "c5909098e1a6a33dc7bc06a5ec1d7abae074638c",
    "kind": "fix",
    "scope": "cli",
    "summary": "revise flags",
    "breaking": true,
    "breaking_detail": "use the new flag in scripts."
  }
]
```

An empty range prints a short message in Markdown or an empty JSON array.
Invalid arguments exit with status 2, and Git or filesystem errors exit
with status 1. Error messages go to standard error.

`--format bump` prints `major` for a breaking change, `minor` for a
feature, `patch` for a fix, or `none` when the selected commits contain
no version signal. It uses the highest signal and respects the same range
and filters as the other formats. It leaves the repository version as-is.

## Tests

```sh
python3 -m unittest discover -s tests -v
```
