"""Generate release notes from a local Git history."""

import argparse
from dataclasses import dataclass
import subprocess


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str


def run_git(repo: str, *args: str) -> str:
    """Run a read-only Git command in the selected repository."""
    result = subprocess.run(
        ["git", "--no-pager", *args],
        cwd=repo,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Git exited with an error")
    return result.stdout


def read_commits(repo: str, revision: str) -> list[Commit]:
    # NUL delimiters keep Unicode and punctuation in subjects intact.
    output = run_git(
        repo,
        "log",
        "--no-merges",
        "--no-patch",
        "--no-notes",
        "--no-show-signature",
        "--no-decorate",
        "--no-color",
        "--encoding=UTF-8",
        "-z",
        "--format=%H%x00%s",
        "--end-of-options",
        revision,
        "--",
    )
    if not output:
        return []

    fields = output.removesuffix("\0").split("\0")
    return [Commit(sha, subject) for sha, subject in zip(fields[::2], fields[1::2])]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", nargs="?", default="HEAD", help="Git revision or range")
    parser.add_argument("--repo", default=".", help="repository directory (default: current directory)")
    args = parser.parse_args(argv)

    try:
        commits = read_commits(args.repo, args.revision)
    except (OSError, RuntimeError) as error:
        parser.exit(1, f"git-range-notes: {error}\n")

    for commit in commits:
        print(f"{commit.sha[:12]} {commit.subject}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
