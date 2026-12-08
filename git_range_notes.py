"""Generate release notes from a local Git history."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import re
import subprocess


SECTIONS = {
    "feat": "Features",
    "fix": "Fixes",
    "perf": "Performance",
    "revert": "Reverts",
    "docs": "Documentation",
    "other": "Other changes",
}
CONVENTIONAL_SUBJECT = re.compile(
    r"(?P<kind>[a-zA-Z][a-zA-Z0-9-]*)(?:\((?P<scope>[^()\r\n]+)\))?: +(?P<summary>.+)"
)


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str


@dataclass(frozen=True)
class Entry:
    sha: str
    kind: str
    scope: str | None
    summary: str


def classify(commit: Commit) -> Entry:
    subject = commit.subject.strip()
    match = CONVENTIONAL_SUBJECT.fullmatch(subject)
    if match:
        return Entry(
            commit.sha,
            match["kind"].lower(),
            match["scope"],
            match["summary"],
        )
    kind = "revert" if subject.startswith('Revert "') else "other"
    return Entry(commit.sha, kind, None, subject or "(no subject)")


def escape_markdown(value: str) -> str:
    """Keep Git subjects and scopes as plain text inside Markdown."""
    return re.sub(r"([\\`*_{}\[\]()<>#!~&|])", r"\\\1", value)


def render_markdown(entries: list[Entry]) -> str:
    if not entries:
        return "# Release notes\n\nNo commits in this range."

    groups: dict[str, list[Entry]] = defaultdict(list)
    for entry in entries:
        groups[SECTIONS.get(entry.kind, SECTIONS["other"])].append(entry)

    lines = ["# Release notes"]
    for heading in SECTIONS.values():
        if heading not in groups:
            continue
        lines.extend(("", f"## {heading}", ""))
        for entry in groups[heading]:
            scope = f"**{escape_markdown(entry.scope)}:** " if entry.scope else ""
            lines.append(f"- {scope}{escape_markdown(entry.summary)} (`{entry.sha[:12]}`)")
    return "\n".join(lines)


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

    print(render_markdown([classify(commit) for commit in commits]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
