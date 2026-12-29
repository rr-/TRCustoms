import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.check_commit_msg import check, main


class CommitMessageTests(unittest.TestCase):
    def test_accepts_module_prefixes(self) -> None:
        for message in (
            "levels: add labels",
            "backend+frontend: share labels\n\n"
            "Explain the change.\n\nCloses #501",
            "scripts/check_commit_msg.py: require prefixes",
            "community_events: show the host",
            "Merge pull request #501 from rr-/labels",
            'Revert "levels: add labels"',
            "fixup! levels: add labels",
            "",
        ):
            with self.subTest(message=message):
                self.assertEqual(check(message), [])

    def test_rejects_missing_prefixes_and_change_types(self) -> None:
        for message in (
            "Add level labels and enforce theme colors",
            "Overhaul level uploads and add AI disclosure",
            "feat: add labels",
            "fix(levels): preserve drafts",
            "feat!: change the API",
            "frontend+fix: repair labels",
            "fix/frontend: repair labels",
            "docs: explain uploads",
            "ci: lint commits",
            "Levels: add labels",
            "level-labels: add icons",
            "backend,frontend: add labels",
        ):
            with self.subTest(message=message):
                self.assertTrue(check(message))

    def test_checks_lengths_and_separation(self) -> None:
        self.assertEqual(check("levels: " + "x" * 42), [])
        self.assertTrue(check("levels: " + "x" * 43))
        self.assertEqual(check("levels: add labels\n\n" + "x" * 72), [])
        self.assertTrue(check("levels: add labels\n\n" + "x" * 73))
        self.assertTrue(check("levels: add labels\nBody without a blank line"))
        self.assertTrue(check("levels: add labels."))

    def test_rejects_trailers(self) -> None:
        for trailer in (
            "Co-Authored-By: Someone <someone@example.com>",
            "signed-off-by: Someone <someone@example.com>",
            "Reviewed-by: Someone",
            "Refs: ATLAS-1234",
            "Custom-Metadata: value\n  continued value",
        ):
            with self.subTest(trailer=trailer):
                self.assertTrue(
                    check(f"levels: add labels\n\nExplain why.\n\n{trailer}")
                )

    def test_allows_normal_body_paragraphs_with_colons(self) -> None:
        self.assertEqual(
            check(
                "levels: add labels\n\n"
                "Note: labels are calculated from public levels.\n"
                "Pending levels do not affect a builder's debut."
            ),
            [],
        )

    def test_ignores_comments_and_verbose_diff(self) -> None:
        self.assertEqual(
            check(
                "levels: add labels\n\n# Please enter the commit message.\n"
                "# ------------------------ >8 ------------------------\n"
                "diff --git a/" + "x" * 100
            ),
            [],
        )

    def test_message_file_entrypoint(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            message = Path(directory) / "COMMIT_EDITMSG"
            message.write_text("Add level labels", encoding="utf-8")
            with patch("sys.stderr"):
                self.assertEqual(main(["checker", str(message)]), 1)
            message.write_text("levels: add labels", encoding="utf-8")
            self.assertEqual(main(["checker", str(message)]), 0)

    def test_revision_entrypoint(self) -> None:
        with patch(
            "scripts.check_commit_msg.git_output",
            return_value="levels: add labels",
        ) as git:
            self.assertEqual(main(["checker", "--rev", "HEAD"]), 0)
        git.assert_called_once_with("log", "-1", "--format=%B", "HEAD", "--")

    def test_range_checks_every_commit(self) -> None:
        with (
            patch(
                "scripts.check_commit_msg.git_output",
                side_effect=[
                    "abc\ndef\n",
                    "levels: add labels",
                    "Missing prefix",
                ],
            ) as git,
            patch("sys.stderr"),
        ):
            self.assertEqual(main(["checker", "--range", "base..head"]), 1)
        self.assertEqual(git.call_count, 3)

    def test_invalid_revision_is_not_silently_accepted(self) -> None:
        with patch(
            "scripts.check_commit_msg.git_output",
            side_effect=subprocess.CalledProcessError(128, ["git"]),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                main(["checker", "--rev", "missing"])
