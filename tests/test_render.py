import unittest

from git_range_notes import Commit, classify, render_markdown


class MarkdownTitleTests(unittest.TestCase):
    def test_title_is_preserved_with_entries(self):
        entry = classify(Commit("a" * 40, "feat: generate notes", ""))

        result = render_markdown([entry], "Version 1.1.0")

        self.assertTrue(result.startswith("# Version 1.1.0\n\n## Features\n"))

    def test_title_is_escaped_for_an_empty_range(self):
        result = render_markdown([], "Version 1.1.0\n# next")

        self.assertEqual(result, "# Version 1.1.0 \\# next\n\nNo commits in this range.")


class MarkdownEntryTests(unittest.TestCase):
    def test_leading_list_markers_render_as_literal_text(self):
        for subject, expected in (
            ("- Next steps", r"\- Next steps"),
            ("+ Prerequisites", r"\+ Prerequisites"),
            ("3. Review", r"3\. Review"),
            ("1) Confirm", r"1\) Confirm"),
            ("-", r"\-"),
        ):
            with self.subTest(subject=subject):
                entry = classify(Commit("a" * 40, f"fix: {subject}", ""))
                self.assertEqual(render_markdown([entry]).splitlines()[-1], f"- {expected} (`aaaaaaaaaaaa`)")

    def test_non_list_punctuation_remains_readable(self):
        entry = classify(Commit("b" * 40, "fix: v2.2 supports C++ and side-by-side output", ""))

        self.assertIn("v2.2 supports C++ and side-by-side output", render_markdown([entry]))
