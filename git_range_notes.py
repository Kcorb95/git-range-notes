"""Generate release notes from a local Git history."""

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date
import json
import re
import subprocess


BREAKING_HEADING = "Breaking changes"
GIT_EPOCH = date(1970, 1, 1)
SECONDS_PER_DAY = 24 * 60 * 60
SECTIONS = {
    "feat": "Features",
    "fix": "Fixes",
    "perf": "Performance",
    "revert": "Reverts",
    "docs": "Documentation",
    "other": "Other changes",
}
CONVENTIONAL_SUBJECT = re.compile(
    r"(?P<kind>[a-zA-Z][a-zA-Z0-9-]*)(?:\((?P<scope>[^()\r\n]+)\))?"
    r"(?P<breaking>!)?: +(?P<summary>.+)"
)
FOOTER = re.compile(
    r"(?P<token>BREAKING CHANGE|[a-zA-Z][a-zA-Z0-9-]*)"
    r"(?P<separator>: +| (?=#))(?P<value>.+)"
)
LEADING_LIST_MARKER = re.compile(r"^([-+]|[0-9]{1,9}\.)(?= |$)")


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str
    body: str


@dataclass(frozen=True)
class Entry:
    sha: str
    kind: str
    scope: str | None
    summary: str
    breaking: bool
    breaking_detail: str | None


def breaking_footer(body: str) -> str | None:
    """Read a breaking-change trailer and its indented continuation paragraphs."""
    paragraphs = re.split(r"\n(?:[ \t]*\n)+", body.rstrip().lstrip("\n"))
    start = len(paragraphs)
    for index in range(len(paragraphs) - 1, -1, -1):
        first_line = paragraphs[index].partition("\n")[0]
        if not first_line.startswith((" ", "\t")) and FOOTER.fullmatch(first_line) is None:
            break
        start = index
    lines = "\n".join(paragraphs[start:]).splitlines()
    if not lines or not FOOTER.fullmatch(lines[0]):
        return None

    details = []
    for line in lines:
        footer = FOOTER.fullmatch(line)
        if footer:
            if details:
                break
            is_breaking_token = footer["token"] in {"BREAKING CHANGE", "BREAKING-CHANGE"}
            value = footer["value"].strip()
            if is_breaking_token and footer["separator"].startswith(":") and value:
                details.append(value)
        elif details and line.strip():
            details.append(line.strip())
    return " ".join(details) if details else None


def classify(commit: Commit) -> Entry:
    subject = commit.subject.strip()
    match = CONVENTIONAL_SUBJECT.fullmatch(subject)
    detail = breaking_footer(commit.body)
    if match:
        return Entry(
            commit.sha,
            match["kind"].lower(),
            match["scope"],
            match["summary"],
            bool(match["breaking"] or detail),
            detail,
        )
    kind = "revert" if subject.startswith('Revert "') else "other"
    return Entry(commit.sha, kind, None, subject or "(no subject)", bool(detail), detail)


def escape_markdown(value: str) -> str:
    """Keep headings and commit text on one line and escape Markdown syntax."""
    value = re.sub(r"[\x00-\x1f\x7f-\x9f]+", " ", value).strip()
    escaped = re.sub(r"([\\`*_{}\[\]()<>#!~&|])", r"\\\1", value)
    # A marker at the start of an entry can otherwise introduce a nested list.
    return LEADING_LIST_MARKER.sub(lambda match: match[0][:-1] + "\\" + match[0][-1], escaped)


def render_markdown(
    entries: list[Entry],
    title: str = "Release notes",
    *,
    github_repo: str | None = None,
) -> str:
    title_line = f"# {escape_markdown(title) or 'Release notes'}"
    if not entries:
        return f"{title_line}\n\nNo commits in this range."

    groups: dict[str, list[Entry]] = defaultdict(list)
    for entry in entries:
        heading = BREAKING_HEADING if entry.breaking else SECTIONS.get(entry.kind, SECTIONS["other"])
        groups[heading].append(entry)

    lines = [title_line]
    for heading in (BREAKING_HEADING, *SECTIONS.values()):
        if heading not in groups:
            continue
        lines.extend(("", f"## {heading}", ""))
        for entry in groups[heading]:
            scope = f"**{escape_markdown(entry.scope)}:** " if entry.scope else ""
            detail = f" — {escape_markdown(entry.breaking_detail)}" if entry.breaking_detail else ""
            reference = f"`{entry.sha[:12]}`"
            if github_repo:
                reference = f"[{reference}](https://github.com/{github_repo}/commit/{entry.sha})"
            lines.append(f"- {scope}{escape_markdown(entry.summary)}{detail} ({reference})")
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


def range_since_tag(repo: str, pattern: str | None = None) -> str:
    """Find the closest tag on the first-parent history of HEAD."""
    match = [] if pattern is None else [f"--match={pattern}"]
    try:
        tag = run_git(repo, "describe", "--tags", "--abbrev=0", "--first-parent", *match, "HEAD")
    except RuntimeError as error:
        qualifier = "" if pattern is None else f" matching {pattern!r}"
        raise RuntimeError(
            f"could not resolve a release tag{qualifier}. Fetch the tags or pass an explicit range.\n{error}"
        ) from error
    tag = tag.rstrip("\n")
    return f"refs/tags/{tag}..HEAD"


def read_commits(
    repo: str,
    revision: str,
    paths: list[str],
    *,
    first_parent: bool = False,
    include_merges: bool = False,
    since: date | None = None,
    until: date | None = None,
) -> list[Commit]:
    history_options = []
    if first_parent:
        history_options.append("--first-parent")
    if not include_merges:
        history_options.append("--no-merges")
    # Git's raw timestamp syntax bypasses its approximate date parser.
    if since is not None and since > GIT_EPOCH:
        lower_bound = (since - GIT_EPOCH).days * SECONDS_PER_DAY
        history_options.append(f"--since-as-filter=@{lower_bound} +0000")
    if until is not None:
        if until < GIT_EPOCH:
            history_options.append("--max-count=0")
        else:
            upper_bound = (until - GIT_EPOCH).days * SECONDS_PER_DAY + SECONDS_PER_DAY - 1
            history_options.append(f"--until=@{upper_bound} +0000")

    # NUL delimiters keep Unicode and punctuation in subjects intact.
    output = run_git(
        repo,
        "log",
        *history_options,
        "--no-patch",
        "--no-notes",
        "--no-show-signature",
        "--no-decorate",
        "--no-color",
        "--encoding=UTF-8",
        "-z",
        "--format=%H%x00%s%x00%b",
        "--end-of-options",
        revision,
        "--",
        *paths,
    )
    if not output:
        return []

    fields = output.removesuffix("\0").split("\0")
    if len(fields) % 3:
        raise RuntimeError("Git returned an incomplete commit record")
    return [Commit(*fields[index:index + 3]) for index in range(0, len(fields), 3)]


def github_repository(value: str) -> str:
    owner, separator, repository = value.partition("/")
    if (
        not separator
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", owner)
        or not re.fullmatch(r"[A-Za-z0-9_.-]+", repository)
        or repository in {".", ".."}
    ):
        raise argparse.ArgumentTypeError("expected a GitHub repository in OWNER/REPO form")
    return value


def calendar_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a calendar date in YYYY-MM-DD form") from None
    if parsed.isoformat() != value:
        raise argparse.ArgumentTypeError("expected a calendar date in YYYY-MM-DD form")
    return parsed


def recommend_bump(entries: list[Entry]) -> str:
    """Apply the version signals defined by Conventional Commits."""
    if any(entry.breaking for entry in entries):
        return "major"
    kinds = {entry.kind for entry in entries}
    if "feat" in kinds:
        return "minor"
    if "fix" in kinds:
        return "patch"
    return "none"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="git-range-notes", description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("revision", nargs="?", help="Git revision or range (default: HEAD)")
    selection.add_argument(
        "--since-tag", action="store_true",
        help="start after the closest tag on the first-parent history of HEAD",
    )
    parser.add_argument(
        "--tag-pattern", metavar="GLOB",
        help="match the tag name against a Git glob when using --since-tag",
    )
    parser.add_argument("--repo", default=".", help="repository directory (default: current directory)")
    parser.add_argument(
        "--path", action="append", default=[], metavar="PATHSPEC",
        help="include commits touching a Git pathspec (repeatable)",
    )
    parser.add_argument(
        "--type", action="append", default=[], type=str.lower, metavar="TYPE",
        help="include a Conventional Commits type (repeatable)",
    )
    parser.add_argument(
        "--exclude-type", action="append", default=[], type=str.lower, metavar="TYPE",
        help="exclude a Conventional Commits type even when selected by --type (repeatable)",
    )
    parser.add_argument(
        "--scope", action="append", default=[], type=str.casefold, metavar="SCOPE",
        help="include a Conventional Commits scope (repeatable)",
    )
    parser.add_argument("--breaking-only", action="store_true", help="include only breaking changes")
    parser.add_argument("--first-parent", action="store_true", help="follow the mainline of the selected history")
    parser.add_argument("--include-merges", action="store_true", help="include merge commit messages")
    parser.add_argument(
        "--since", type=calendar_date, metavar="YYYY-MM-DD",
        help="include commits on or after this UTC date",
    )
    parser.add_argument(
        "--until", type=calendar_date, metavar="YYYY-MM-DD",
        help="include commits on or before this UTC date",
    )
    parser.add_argument(
        "--format", choices=("markdown", "json", "bump"), default="markdown",
        help="output format (default: markdown)",
    )
    parser.add_argument("--title", help="Markdown heading (default: Release notes)")
    parser.add_argument(
        "--github-repo", type=github_repository, metavar="OWNER/REPO",
        help="link commit IDs to this GitHub repository in Markdown output",
    )
    args = parser.parse_args(argv)
    if args.title is not None and args.format != "markdown":
        parser.error("--title requires Markdown output")
    if args.github_repo is not None and args.format != "markdown":
        parser.error("--github-repo requires Markdown output")
    if args.revision == "":
        parser.error("revision cannot be empty")
    if args.tag_pattern is not None and not args.since_tag:
        parser.error("--tag-pattern requires --since-tag")
    if args.since is not None and args.until is not None and args.since > args.until:
        parser.error("--since must be on or before --until")

    try:
        if args.since_tag:
            revision = range_since_tag(args.repo, args.tag_pattern)
        else:
            revision = args.revision or "HEAD"
        commits = read_commits(
            args.repo, revision, args.path,
            first_parent=args.first_parent, include_merges=args.include_merges,
            since=args.since, until=args.until,
        )
    except (OSError, RuntimeError) as error:
        parser.exit(1, f"git-range-notes: {error}\n")

    entries = [classify(commit) for commit in commits]
    if args.type:
        allowed_types = set(args.type)
        entries = [entry for entry in entries if entry.kind in allowed_types]
    if args.exclude_type:
        excluded_types = set(args.exclude_type)
        entries = [entry for entry in entries if entry.kind not in excluded_types]
    if args.scope:
        allowed_scopes = set(args.scope)
        entries = [
            entry for entry in entries
            if entry.scope is not None and entry.scope.casefold() in allowed_scopes
        ]
    if args.breaking_only:
        entries = [entry for entry in entries if entry.breaking]
    if args.format == "json":
        print(json.dumps([asdict(entry) for entry in entries], ensure_ascii=False, indent=2))
    elif args.format == "bump":
        print(recommend_bump(entries))
    else:
        print(render_markdown(entries, args.title or "Release notes", github_repo=args.github_repo))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
