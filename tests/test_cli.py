import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "git_range_notes.py"


class ReleaseNotesCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.repo = Path(workspace.name) / "release example"
        cls.repo.mkdir()
        cls.env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        cls.git("init", "-q", "-b", "main")
        cls.git("config", "user.name", "Test Author")
        cls.git("config", "user.email", "test@example.test")
        cls.commit("cli/version.txt", "feat(cli): add initial CLI", timestamp="2025-03-01T23:59:59Z")
        cls.git("tag", "v1.0.0")
        cls.git("tag", "cli-v1.0.0")

        cls.git("checkout", "-q", "-b", "docs")
        cls.commit("docs/usage.md", "docs: explain café options <in Markdown>", timestamp="2025-03-02T23:59:59Z")
        cls.git("tag", "docs-preview")

        cls.git("checkout", "-q", "main")
        cls.fix_sha = cls.commit(
            "cli/flags.txt",
            "fix(cli): revise flags",
            "Update the CLI interface.\n\nBREAKING CHANGE: use the new flag\n\n  in scripts.\nRefs #42",
            timestamp="2025-03-02T00:00:00Z",
        )
        cls.git("tag", "web-v2.0.0")
        cls.git("merge", "-q", "--no-ff", "docs", "-m", "Merge docs", timestamp="2025-03-03T00:00:00Z")
        cls.commit("web/index.html", "Refresh the landing page", timestamp="2025-03-03T00:00:01Z")

    @classmethod
    def git(cls, *args, timestamp=None):
        env = cls.env.copy()
        if timestamp is not None:
            env.update(GIT_AUTHOR_DATE=timestamp, GIT_COMMITTER_DATE=timestamp)
        return subprocess.run(
            ["git", *args], cwd=cls.repo, env=env, check=True,
            capture_output=True, encoding="utf-8",
        ).stdout.strip()

    @classmethod
    def commit(cls, path, subject, body=None, *, timestamp):
        target = cls.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(subject + "\n", encoding="utf-8")
        cls.git("add", "--", path)
        message = ["-m", subject] if body is None else ["-m", subject, "-m", body]
        cls.git("commit", "-q", *message, timestamp=timestamp)
        return cls.git("rev-parse", "HEAD")

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.repo), *args],
            env=self.env, capture_output=True, encoding="utf-8",
        )

    def test_tag_selection_follows_first_parent_and_includes_merged_changes(self):
        result = self.run_cli("--since-tag", "--title", "Version 2.0.0")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("# Version 2.0.0\n\n## Documentation"))
        self.assertIn(r"explain café options \<in Markdown\>", result.stdout)
        self.assertIn("Refresh the landing page", result.stdout)
        self.assertNotIn("Refs #42", result.stdout)
        self.assertNotIn("Merge docs", result.stdout)
        self.assertNotIn("initial CLI", result.stdout)
        self.assertNotIn("revise flags", result.stdout)

    def test_tag_pattern_selects_a_component_boundary(self):
        result = self.run_cli("--since-tag", "--tag-pattern", "cli-v*", "--path", "cli")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("**cli:** revise flags — use the new flag in scripts.", result.stdout)
        self.assertNotIn("initial CLI", result.stdout)

    def test_missing_tag_pattern_reports_an_explicit_range_fallback(self):
        result = self.run_cli("--since-tag", "--tag-pattern", "mobile-v*")

        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("mobile-v*", result.stderr)
        self.assertIn("pass an explicit range", result.stderr)

    def test_tag_pattern_requires_tag_selection(self):
        result = self.run_cli("HEAD", "--tag-pattern", "cli-v*")

        self.assertEqual(result.returncode, 2)
        self.assertIn("--tag-pattern requires --since-tag", result.stderr)

    def test_json_preserves_scope_full_sha_and_breaking_metadata(self):
        result = self.run_cli("v1.0.0..HEAD", "--path", "cli", "--format", "json")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [{
            "sha": self.fix_sha,
            "kind": "fix",
            "scope": "cli",
            "summary": "revise flags",
            "breaking": True,
            "breaking_detail": "use the new flag in scripts.",
        }])

    def test_repeated_path_filters_include_changes_to_either_path(self):
        result = self.run_cli(
            "v1.0.0..HEAD", "--path", "docs", "--path", "web", "--format", "json",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertCountEqual(
            [entry["summary"] for entry in json.loads(result.stdout)],
            ["explain café options <in Markdown>", "Refresh the landing page"],
        )

    def test_empty_range_is_a_success(self):
        result = self.run_cli("HEAD..HEAD", "--format", "json")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [])

    def test_date_window_includes_both_edges_of_a_utc_day(self):
        result = self.run_cli("--since", "2025-03-02", "--until", "2025-03-02", "--format", "json")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertCountEqual([entry["kind"] for entry in json.loads(result.stdout)], ["fix", "docs"])

    def test_date_window_rejects_invalid_and_inverted_dates(self):
        cases = [
            (("--since", "2025-02-29"), "YYYY-MM-DD"),
            (("--since", "2025-03-02", "--until", "2025-03-01"), "on or before"),
        ]
        for args, message in cases:
            with self.subTest(args=args):
                result = self.run_cli(*args)

                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn(message, result.stderr)

    def test_wide_date_window_preserves_all_commits(self):
        unfiltered = self.run_cli("v1.0.0..HEAD", "--format", "json")
        result = self.run_cli(
            "v1.0.0..HEAD", "--since", "0001-01-01", "--until", "9999-12-31", "--format", "json",
        )

        self.assertEqual(unfiltered.returncode, 0, unfiltered.stderr)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(unfiltered.stdout))
        self.assertEqual(json.loads(result.stdout), json.loads(unfiltered.stdout))

    def test_date_windows_outside_the_history_have_no_commits(self):
        for args in [("--until", "1969-12-31"), ("--since", "9999-12-31")]:
            with self.subTest(args=args):
                result = self.run_cli(*args, "--format", "json")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), [])

    def test_first_parent_can_show_merge_titles_without_topic_commits(self):
        result = self.run_cli("v1.0.0..HEAD", "--first-parent", "--include-merges", "--format", "json")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            [entry["summary"] for entry in json.loads(result.stdout)],
            ["Refresh the landing page", "Merge docs", "revise flags"],
        )

    def test_including_merges_keeps_topic_commits_by_default(self):
        result = self.run_cli("v1.0.0..HEAD", "--include-merges", "--format", "json")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertCountEqual(
            [entry["summary"] for entry in json.loads(result.stdout)],
            ["Refresh the landing page", "Merge docs", "revise flags", "explain café options <in Markdown>"],
        )

    def test_type_filters_keep_any_selected_type(self):
        result = self.run_cli("v1.0.0..HEAD", "--type", "FIX", "--type", "docs", "--format", "json")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertCountEqual([entry["kind"] for entry in json.loads(result.stdout)], ["fix", "docs"])

    def test_breaking_filter_intersects_with_type_filter(self):
        breaking = self.run_cli("v1.0.0..HEAD", "--breaking-only", "--type", "fix", "--format", "json")
        excluded = self.run_cli("v1.0.0..HEAD", "--breaking-only", "--type", "docs", "--format", "json")

        self.assertEqual(breaking.returncode, 0, breaking.stderr)
        self.assertEqual(excluded.returncode, 0, excluded.stderr)
        self.assertEqual([entry["sha"] for entry in json.loads(breaking.stdout)], [self.fix_sha])
        self.assertEqual(json.loads(excluded.stdout), [])

    def test_scope_filter_preserves_the_original_scope_in_output(self):
        result = self.run_cli("v1.0.0..HEAD", "--scope", "CLI", "--scope", "api", "--format", "json")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            [(entry["sha"], entry["scope"]) for entry in json.loads(result.stdout)],
            [(self.fix_sha, "cli")],
        )

    def test_type_exclusion_takes_priority_over_selection(self):
        result = self.run_cli(
            "v1.0.0..HEAD", "--type", "fix", "--type", "docs",
            "--exclude-type", "FIX", "--exclude-type", "other", "--format", "json",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([entry["kind"] for entry in json.loads(result.stdout)], ["docs"])

    def test_bump_output_respects_selection_filters(self):
        cases = [
            (("v1.0.0..HEAD",), "major"),
            (("HEAD", "--type", "feat"), "minor"),
            (("v1.0.0..HEAD", "--path", "docs"), "none"),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                result = self.run_cli(*args, "--format", "bump")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, expected + "\n")

    def test_invalid_revision_reports_an_error_without_output(self):
        result = self.run_cli("unknown-revision..HEAD", "--format", "json")

        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("unknown-revision..HEAD", result.stderr)

    def test_github_links_use_the_full_sha_with_a_short_label(self):
        result = self.run_cli("v1.0.0..HEAD", "--path", "cli", "--github-repo", "project/repo")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            f"[`{self.fix_sha[:12]}`](https://github.com/project/repo/commit/{self.fix_sha})",
            result.stdout,
        )

    def test_github_link_rejects_a_full_url_in_place_of_owner_and_repo(self):
        result = self.run_cli("--github-repo", "https://github.com/project/repo")

        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("OWNER/REPO", result.stderr)

    def test_tag_selection_and_explicit_revision_are_mutually_exclusive(self):
        result = self.run_cli("v1.0.0..HEAD", "--since-tag")

        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("--since-tag", result.stderr)
