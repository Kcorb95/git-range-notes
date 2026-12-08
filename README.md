# Git Range Notes

Git Range Notes lists the commits in a Git revision range. It uses Python 3.10+
and Git and runs without installing Python packages.

```sh
python3 /path/to/git_range_notes.py v1.0.0..HEAD --repo /path/to/repository
```

Use any Git revision range. Without one, the command reads the history
reachable from `HEAD`. Merge commits are skipped.
