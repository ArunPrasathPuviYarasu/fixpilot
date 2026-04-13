#!/usr/bin/env python3
"""Unit tests for config_loader.py"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config_loader import parse_yaml, validate_config, _parse_yaml_value


class TestParseYamlValue(unittest.TestCase):
    def test_null_values(self):
        self.assertIsNone(_parse_yaml_value(""))
        self.assertIsNone(_parse_yaml_value("~"))
        self.assertIsNone(_parse_yaml_value("null"))

    def test_booleans(self):
        self.assertTrue(_parse_yaml_value("true"))
        self.assertTrue(_parse_yaml_value("True"))
        self.assertTrue(_parse_yaml_value("yes"))
        self.assertFalse(_parse_yaml_value("false"))
        self.assertFalse(_parse_yaml_value("False"))
        self.assertFalse(_parse_yaml_value("no"))

    def test_integers(self):
        self.assertEqual(_parse_yaml_value("42"), 42)
        self.assertEqual(_parse_yaml_value("0"), 0)
        self.assertEqual(_parse_yaml_value("-5"), -5)

    def test_floats(self):
        self.assertEqual(_parse_yaml_value("3.14"), 3.14)

    def test_strings(self):
        self.assertEqual(_parse_yaml_value("hello"), "hello")
        self.assertEqual(_parse_yaml_value('"quoted"'), "quoted")
        self.assertEqual(_parse_yaml_value("'single'"), "single")

    def test_inline_list(self):
        self.assertEqual(_parse_yaml_value("[a, b, c]"), ["a", "b", "c"])
        self.assertEqual(_parse_yaml_value("[]"), [])

    def test_inline_dict(self):
        self.assertEqual(_parse_yaml_value("{a: 1, b: 2}"), {"a": 1, "b": 2})
        self.assertEqual(_parse_yaml_value("{}"), {})


class TestParseYaml(unittest.TestCase):
    def test_simple_key_value(self):
        result = parse_yaml("name: hello\nversion: 1")
        self.assertEqual(result["name"], "hello")
        self.assertEqual(result["version"], 1)

    def test_nested_dict(self):
        yaml = "parent:\n  child1: a\n  child2: b"
        result = parse_yaml(yaml)
        self.assertEqual(result["parent"]["child1"], "a")
        self.assertEqual(result["parent"]["child2"], "b")

    def test_list_of_strings(self):
        yaml = "items:\n  - apple\n  - banana\n  - cherry"
        result = parse_yaml(yaml)
        self.assertEqual(result["items"], ["apple", "banana", "cherry"])

    def test_list_of_dicts(self):
        yaml = """notifications:
  - type: slack
    webhook_env: SLACK_URL
    on_events: [pr_created, fix_failed]
  - type: teams
    webhook_env: TEAMS_URL
    on_events: [pr_created]"""
        result = parse_yaml(yaml)
        self.assertEqual(len(result["notifications"]), 2)
        self.assertEqual(result["notifications"][0]["type"], "slack")
        self.assertEqual(result["notifications"][0]["webhook_env"], "SLACK_URL")
        self.assertEqual(result["notifications"][0]["on_events"], ["pr_created", "fix_failed"])
        self.assertEqual(result["notifications"][1]["type"], "teams")

    def test_inline_list_in_dict(self):
        yaml = "git_host:\n  pr_labels: [bug-fix, automated]\n  type: github"
        result = parse_yaml(yaml)
        self.assertEqual(result["git_host"]["pr_labels"], ["bug-fix", "automated"])
        self.assertEqual(result["git_host"]["type"], "github")

    def test_comments_skipped(self):
        yaml = "# top comment\nname: test\n# middle comment\nvalue: 42"
        result = parse_yaml(yaml)
        self.assertEqual(result["name"], "test")
        self.assertEqual(result["value"], 42)

    def test_inline_comment_stripped(self):
        yaml = "name: test # this is a comment"
        result = parse_yaml(yaml)
        self.assertEqual(result["name"], "test")

    def test_empty_doc(self):
        self.assertEqual(parse_yaml(""), {})
        self.assertEqual(parse_yaml("# only comments\n# here"), {})

    def test_deeply_nested(self):
        yaml = """level1:
  level2:
    level3: deep"""
        result = parse_yaml(yaml)
        self.assertEqual(result["level1"]["level2"]["level3"], "deep")

    def test_workspace_repos_config(self):
        yaml = """workspace:
  path: /home/user/code
  repos:
    - name: backend
      path: backend
      test_command: "go test ./..."
      build_command: "go build ./..."
    - name: frontend
      path: frontend
      test_command: "npm test"
      build_command: "npm run build" """
        result = parse_yaml(yaml)
        self.assertEqual(result["workspace"]["path"], "/home/user/code")
        self.assertEqual(len(result["workspace"]["repos"]), 2)
        self.assertEqual(result["workspace"]["repos"][0]["name"], "backend")
        self.assertEqual(result["workspace"]["repos"][0]["test_command"], "go test ./...")
        self.assertEqual(result["workspace"]["repos"][1]["name"], "frontend")


class TestValidateConfig(unittest.TestCase):
    def _minimal_valid_config(self):
        return {
            "auth": {"strategy": "api_token"},
            "issue_tracker": {"type": "github_issues", "github_issues": {"repo": "owner/repo"}},
            "git_host": {"type": "github"},
            "guardrails": {"test_command": "echo test", "max_files_changed": 10, "max_lines_changed": 500},
        }

    def test_valid_minimal_config(self):
        errors = validate_config(self._minimal_valid_config())
        self.assertEqual(errors, [])

    def test_missing_issue_tracker(self):
        config = self._minimal_valid_config()
        del config["issue_tracker"]
        errors = validate_config(config)
        self.assertIn("Missing 'issue_tracker' section", errors)

    def test_invalid_tracker_type(self):
        config = self._minimal_valid_config()
        config["issue_tracker"]["type"] = "trello"
        errors = validate_config(config)
        self.assertTrue(any("Invalid issue_tracker.type" in e for e in errors))

    def test_jira_missing_fields_api_token(self):
        config = self._minimal_valid_config()
        config["auth"] = {"strategy": "api_token"}
        config["issue_tracker"] = {"type": "jira", "jira": {}}
        errors = validate_config(config)
        self.assertTrue(any("domain" in e for e in errors))
        self.assertTrue(any("project" in e for e in errors))

    def test_jira_mcp_only_needs_project_and_cloud_id(self):
        config = self._minimal_valid_config()
        config["auth"] = {"strategy": "mcp", "mcp": {"atlassian_cloud_id": "abc-123"}}
        config["issue_tracker"] = {"type": "jira", "jira": {"project": "PROJ"}}
        errors = validate_config(config)
        self.assertEqual(errors, [])

    def test_jira_mcp_missing_cloud_id(self):
        config = self._minimal_valid_config()
        config["auth"] = {"strategy": "mcp", "mcp": {}}
        config["issue_tracker"] = {"type": "jira", "jira": {"project": "PROJ"}}
        errors = validate_config(config)
        self.assertTrue(any("cloud_id" in e for e in errors))

    def test_invalid_scan_mode(self):
        config = self._minimal_valid_config()
        config["workspace"] = {"repos": [{"name": "r", "scan_mode": "invalid", "test_command": "echo"}]}
        errors = validate_config(config)
        self.assertTrue(any("scan_mode" in e for e in errors))

    def test_missing_git_host(self):
        config = self._minimal_valid_config()
        del config["git_host"]
        errors = validate_config(config)
        self.assertIn("Missing 'git_host' section", errors)

    def test_missing_guardrails(self):
        config = self._minimal_valid_config()
        del config["guardrails"]
        errors = validate_config(config)
        self.assertIn("Missing 'guardrails' section", errors)

    def test_per_repo_test_command_accepted(self):
        config = self._minimal_valid_config()
        del config["guardrails"]["test_command"]
        config["workspace"] = {"repos": [{"test_command": "go test ./..."}]}
        errors = validate_config(config)
        self.assertEqual(errors, [])

    def test_no_test_command_anywhere(self):
        config = self._minimal_valid_config()
        del config["guardrails"]["test_command"]
        errors = validate_config(config)
        self.assertTrue(any("test_command" in e for e in errors))

    def test_invalid_max_files(self):
        config = self._minimal_valid_config()
        config["guardrails"]["max_files_changed"] = -1
        errors = validate_config(config)
        self.assertTrue(any("max_files_changed" in e for e in errors))

    def test_invalid_notification_type(self):
        config = self._minimal_valid_config()
        config["notifications"] = [{"type": "discord", "webhook_env": "URL"}]
        errors = validate_config(config)
        self.assertTrue(any("discord" in e for e in errors))

    def test_notification_missing_webhook_env(self):
        config = self._minimal_valid_config()
        config["notifications"] = [{"type": "slack"}]
        errors = validate_config(config)
        self.assertTrue(any("webhook_env" in e for e in errors))

    def test_valid_full_config_from_template(self):
        """Parse the actual template file and validate it."""
        template = Path(__file__).parent.parent / "templates" / "fixpilot.yaml"
        if template.exists():
            text = template.read_text()
            config = parse_yaml(text)
            errors = validate_config(config)
            self.assertEqual(errors, [], f"Template validation failed: {errors}")


if __name__ == "__main__":
    unittest.main()
