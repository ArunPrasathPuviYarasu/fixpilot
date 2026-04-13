#!/usr/bin/env python3
"""Unit tests for guardrails.py"""

import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from guardrails import (
    check_clean_tree, check_correct_branch, check_no_concurrent_branches,
    check_diff_limits, check_excluded_paths, check_no_secrets, run_command_check,
)


class TestCheckCleanTree(unittest.TestCase):
    @mock.patch("guardrails.run_cmd")
    def test_clean_tree(self, mock_run):
        mock_run.return_value = (0, "?? untracked.txt\n", "")
        passed, msg = check_clean_tree()
        self.assertTrue(passed)  # Untracked files are OK

    @mock.patch("guardrails.run_cmd")
    def test_dirty_tree(self, mock_run):
        mock_run.return_value = (0, " M modified.go\n?? untracked.txt\n", "")
        passed, msg = check_dirty_tree_helper(mock_run)
        self.assertFalse(passed)
        self.assertIn("modified.go", msg)

    @mock.patch("guardrails.run_cmd")
    def test_git_failure(self, mock_run):
        mock_run.return_value = (1, "", "not a git repo")
        passed, msg = check_clean_tree()
        self.assertFalse(passed)


def check_dirty_tree_helper(mock_run):
    """Helper that calls check_clean_tree with mocked dirty state."""
    mock_run.return_value = (0, " M modified.go\n?? untracked.txt\n", "")
    return check_clean_tree()


class TestCheckCorrectBranch(unittest.TestCase):
    @mock.patch("guardrails.run_cmd")
    def test_on_correct_branch(self, mock_run):
        mock_run.return_value = (0, "main\n", "")
        passed, msg = check_correct_branch({"git_host": {"base_branch": "main"}})
        self.assertTrue(passed)

    @mock.patch("guardrails.run_cmd")
    def test_on_wrong_branch(self, mock_run):
        mock_run.return_value = (0, "feature-branch\n", "")
        passed, msg = check_correct_branch({"git_host": {"base_branch": "main"}})
        self.assertFalse(passed)
        self.assertIn("feature-branch", msg)

    @mock.patch("guardrails.run_cmd")
    def test_defaults_to_main(self, mock_run):
        mock_run.return_value = (0, "main\n", "")
        passed, _ = check_correct_branch({})
        self.assertTrue(passed)


class TestCheckNoConcurrentBranches(unittest.TestCase):
    @mock.patch("guardrails.run_cmd")
    def test_no_branches(self, mock_run):
        mock_run.return_value = (0, "\n", "")
        passed, _ = check_no_concurrent_branches()
        self.assertTrue(passed)

    @mock.patch("guardrails.run_cmd")
    def test_has_concurrent(self, mock_run):
        mock_run.return_value = (0, "  fix/fixpilot/LIS-123\n", "")
        passed, msg = check_no_concurrent_branches()
        self.assertFalse(passed)
        self.assertIn("LIS-123", msg)


class TestCheckDiffLimits(unittest.TestCase):
    @mock.patch("guardrails.run_cmd")
    def test_within_limits(self, mock_run):
        mock_run.return_value = (0, " file.go | 10 ++++\n 1 file changed, 10 insertions(+)\n", "")
        config = {"guardrails": {"max_files_changed": 10, "max_lines_changed": 500}}
        passed, _ = check_diff_limits(config)
        self.assertTrue(passed)

    @mock.patch("guardrails.run_cmd")
    def test_exceeds_file_limit(self, mock_run):
        mock_run.return_value = (0, " 15 files changed, 20 insertions(+), 5 deletions(-)\n", "")
        config = {"guardrails": {"max_files_changed": 10, "max_lines_changed": 500}}
        passed, msg = check_diff_limits(config)
        self.assertFalse(passed)
        self.assertIn("Files changed: 15", msg)

    @mock.patch("guardrails.run_cmd")
    def test_exceeds_line_limit(self, mock_run):
        mock_run.return_value = (0, " 2 files changed, 400 insertions(+), 200 deletions(-)\n", "")
        config = {"guardrails": {"max_files_changed": 10, "max_lines_changed": 500}}
        passed, msg = check_diff_limits(config)
        self.assertFalse(passed)
        self.assertIn("Lines changed: 600", msg)


class TestCheckExcludedPaths(unittest.TestCase):
    @mock.patch("guardrails.run_cmd")
    def test_no_exclusions(self, mock_run):
        mock_run.return_value = (0, "internal/api/server.go\n", "")
        config = {"guardrails": {"excluded_paths": ["vendor/", "node_modules/"]}}
        passed, _ = check_excluded_paths(config)
        self.assertTrue(passed)

    @mock.patch("guardrails.run_cmd")
    def test_excluded_path_modified(self, mock_run):
        mock_run.return_value = (0, "vendor/some/lib.go\n", "")
        config = {"guardrails": {"excluded_paths": ["vendor/"]}}
        passed, msg = check_excluded_paths(config)
        self.assertFalse(passed)
        self.assertIn("vendor", msg)


class TestCheckNoSecrets(unittest.TestCase):
    @mock.patch("guardrails.run_cmd")
    def test_clean_diff(self, mock_run):
        mock_run.return_value = (0, "+func main() {\n+  fmt.Println(\"hello\")\n", "")
        passed, _ = check_no_secrets()
        self.assertTrue(passed)

    @mock.patch("guardrails.run_cmd")
    def test_api_key_detected(self, mock_run):
        mock_run.return_value = (0, '+api_key = "sk-1234567890abcdefghij"\n', "")
        passed, msg = check_no_secrets()
        self.assertFalse(passed)
        self.assertIn("API key", msg)

    @mock.patch("guardrails.run_cmd")
    def test_aws_key_detected(self, mock_run):
        mock_run.return_value = (0, "+AKIAIOSFODNN7EXAMPLE\n", "")
        passed, msg = check_no_secrets()
        self.assertFalse(passed)
        self.assertIn("AWS", msg)


class TestRunCommandCheck(unittest.TestCase):
    @mock.patch("guardrails.run_cmd")
    def test_command_passes(self, mock_run):
        mock_run.return_value = (0, "ok\n", "")
        passed, msg = run_command_check("Test", "echo ok")
        self.assertTrue(passed)
        self.assertIn("PASSED", msg)

    @mock.patch("guardrails.run_cmd")
    def test_command_fails(self, mock_run):
        mock_run.return_value = (1, "", "FAIL: TestSomething\n")
        passed, msg = run_command_check("Test", "go test ./...")
        self.assertFalse(passed)
        self.assertIn("FAILED", msg)

    def test_empty_command_skipped(self):
        passed, msg = run_command_check("Lint", "")
        self.assertTrue(passed)
        self.assertIn("skipped", msg)


if __name__ == "__main__":
    unittest.main()
