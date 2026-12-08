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
