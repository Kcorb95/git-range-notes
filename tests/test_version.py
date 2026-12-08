import unittest

from git_range_notes import Commit, classify, recommend_bump


class VersionBumpTests(unittest.TestCase):
    def test_recommendation_uses_the_highest_conventional_signal(self):
        cases = [
            ([], "none"),
            (["docs: revise usage", "perf: cache the index"], "none"),
            (["fix: handle an empty range", "docs: add an example"], "patch"),
            (["fix: handle an empty range", "feat: add JSON"], "minor"),
            (["feat: add JSON", "chore(config)!: remove a setting"], "major"),
        ]
        for subjects, expected in cases:
            with self.subTest(subjects=subjects):
                entries = [classify(Commit("a" * 40, subject, "")) for subject in subjects]
                self.assertEqual(recommend_bump(entries), expected)
