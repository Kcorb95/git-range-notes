import unittest

from git_range_notes import Commit, breaking_footer, classify, recommend_bump


class BreakingFooterTests(unittest.TestCase):
    def test_indented_paragraphs_stay_with_the_footer(self):
        body = (
            "Describe the validation changes.\n\n"
            "BREAKING-CHANGE: Use --format json.\n\n"
            "\tMigrate the build command.\n\n"
            "  Update any release wrappers.\n\n"
            "Refs #42"
        )
        entry = classify(Commit("a" * 40, "fix(cli): replace option handling", body))

        self.assertEqual(
            entry.breaking_detail,
            "Use --format json. Migrate the build command. Update any release wrappers.",
        )
        self.assertEqual(recommend_bump([entry]), "major")

    def test_unindented_prose_does_not_attach_to_an_earlier_marker(self):
        body = "BREAKING CHANGE: An example marker.\n\nThe documentation includes that example."

        self.assertIsNone(breaking_footer(body))

    def test_empty_breaking_trailer_stays_unclassified(self):
        body = "BREAKING CHANGE:   \nRefs #42"

        self.assertIsNone(breaking_footer(body))
