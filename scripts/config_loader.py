#!/usr/bin/env python3
"""
Load and validate fixpilot.yaml configuration.

Usage:
    python3 scripts/config_loader.py validate [--path PATH]
    python3 scripts/config_loader.py show [--path PATH]

Reads from (in priority order):
    1. --path argument
    2. ./fixpilot.yaml (repo root)
    3. ~/.config/fixpilot.yaml (global)
"""

import json
import os
import sys
from pathlib import Path

# stdlib YAML parser — handles the subset of YAML used in config files
# without requiring PyYAML. Supports: scalars, lists, dicts, comments, multi-line strings.


def _parse_yaml_value(value: str):
    """Parse a YAML scalar value."""
    value = value.strip()
    if not value or value == "~" or value == "null":
        return None
    if value in ("true", "True", "yes", "on"):
        return True
    if value in ("false", "False", "no", "off"):
        return False
    # Quoted string
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    # Integer
    try:
        return int(value)
    except ValueError:
        pass
    # Float
    try:
        return float(value)
    except ValueError:
        pass
    # Inline list: [a, b, c]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        items = []
        for item in inner.split(","):
            items.append(_parse_yaml_value(item.strip()))
        return items
    # Inline dict: {a: b, c: d}
    if value.startswith("{") and value.endswith("}"):
        inner = value[1:-1].strip()
        if not inner:
            return {}
        result = {}
        for pair in inner.split(","):
            if ":" in pair:
                k, v = pair.split(":", 1)
                result[k.strip()] = _parse_yaml_value(v.strip())
        return result
    return value


def parse_yaml(text: str) -> dict:
    """Parse a simple YAML document into a dict. Handles nested keys via indentation."""

    def _clean_lines(text: str) -> list:
        """Pre-process: strip comments, skip blanks, return (indent, content) tuples."""
        result = []
        for line in text.split("\n"):
            stripped = line.lstrip()
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(line) - len(stripped)
            # Remove inline comments (not inside quotes)
            ci = stripped.find(" #")
            if ci > 0:
                stripped = stripped[:ci].rstrip()
            result.append((indent, stripped))
        return result

    def _parse_block(lines: list, start: int, min_indent: int) -> tuple:
        """Recursively parse a block of YAML lines into a dict or list.
        Returns (parsed_value, next_index)."""
        if start >= len(lines):
            return {}, start

        # Determine if this block is a list or dict by looking at first line
        first_indent, first_content = lines[start]
        if first_content.startswith("- "):
            return _parse_list(lines, start, first_indent)
        else:
            return _parse_dict(lines, start, first_indent)

    def _parse_dict(lines: list, start: int, block_indent: int) -> tuple:
        result = {}
        i = start
        while i < len(lines):
            indent, content = lines[i]
            if indent < block_indent:
                break  # Dedented — end of this block
            if indent > block_indent:
                break  # Shouldn't happen at dict level; handled by recursion

            if content.startswith("- "):
                break  # List item at same level — not part of this dict

            if ":" not in content:
                i += 1
                continue

            key, _, value = content.partition(":")
            key = key.strip()
            value = value.strip()

            if value:
                result[key] = _parse_yaml_value(value)
                i += 1
            else:
                # Value is on next lines — recurse
                if i + 1 < len(lines) and lines[i + 1][0] > indent:
                    child, i = _parse_block(lines, i + 1, lines[i + 1][0])
                    result[key] = child
                else:
                    result[key] = None
                    i += 1

        return result, i

    def _parse_list(lines: list, start: int, block_indent: int) -> tuple:
        result = []
        i = start
        while i < len(lines):
            indent, content = lines[i]
            if indent < block_indent:
                break
            if indent > block_indent and not content.startswith("- "):
                # Sub-key of the last list item — skip (handled by dict parse)
                i += 1
                continue
            if not content.startswith("- "):
                break

            item_content = content[2:].strip()

            if ":" in item_content:
                # List of dicts: parse `- key: value` plus any sub-keys
                k, _, v = item_content.partition(":")
                k = k.strip()
                v = v.strip()
                item_dict = {k: _parse_yaml_value(v) if v else None}

                # Check for additional keys at indent + 2 (or more)
                j = i + 1
                while j < len(lines):
                    sub_indent, sub_content = lines[j]
                    if sub_indent <= indent:
                        break
                    if sub_content.startswith("- "):
                        break
                    if ":" in sub_content:
                        sk, _, sv = sub_content.partition(":")
                        sk = sk.strip()
                        sv = sv.strip()
                        if sv:
                            item_dict[sk] = _parse_yaml_value(sv)
                        else:
                            # Nested value under this sub-key
                            if j + 1 < len(lines) and lines[j + 1][0] > sub_indent:
                                child, j = _parse_block(lines, j + 1, lines[j + 1][0])
                                item_dict[sk] = child
                                continue
                            else:
                                item_dict[sk] = None
                    j += 1

                result.append(item_dict)
                i = j
            else:
                # Simple list item
                result.append(_parse_yaml_value(item_content))
                i += 1

        return result, i

    cleaned = _clean_lines(text)
    if not cleaned:
        return {}
    parsed, _ = _parse_dict(cleaned, 0, 0)
    return parsed


def find_config(explicit_path: str = None) -> Path:
    """Find the config file in priority order."""
    if explicit_path:
        p = Path(explicit_path)
        if p.exists():
            return p
        raise FileNotFoundError(f"Config not found at: {explicit_path}")

    # Repo root
    repo_config = Path("fixpilot.yaml")
    if repo_config.exists():
        return repo_config

    # Global config
    global_config = Path.home() / ".config" / "fixpilot.yaml"
    if global_config.exists():
        return global_config

    raise FileNotFoundError(
        "No fixpilot.yaml found. Searched:\n"
        "  1. ./fixpilot.yaml\n"
        "  2. ~/.config/fixpilot.yaml\n"
        "\nRun /bug-configure to create one."
    )


def load_config(path: str = None) -> dict:
    """Load and parse the config file."""
    config_path = find_config(path)
    text = config_path.read_text()
    return parse_yaml(text)


def validate_config(config: dict) -> list:
    """Validate config and return list of errors (empty = valid)."""
    errors = []

    # Auth strategy
    auth = config.get("auth", {})
    auth_strategy = auth.get("strategy", "api_token")  # mcp | api_token
    if auth_strategy not in ("mcp", "api_token"):
        errors.append(f"Invalid auth.strategy: '{auth_strategy}'. Must be: mcp, api_token")

    # Issue tracker
    it = config.get("issue_tracker")
    if not it:
        errors.append("Missing 'issue_tracker' section")
    else:
        it_type = it.get("type")
        if it_type not in ("jira", "linear", "github_issues"):
            errors.append(f"Invalid issue_tracker.type: '{it_type}'. Must be: jira, linear, github_issues")
        if it_type == "jira":
            jira = it.get("jira", {})
            # Projects can be in jira.project OR in teams[].project
            has_jira_project = bool(jira.get("project"))
            has_team_projects = any(t.get("project") for t in config.get("teams", []))
            if not has_jira_project and not has_team_projects:
                errors.append("Missing projects: set issue_tracker.jira.project or define teams[].project")
            # Domain, email, token only required for api_token strategy
            if auth_strategy == "api_token":
                if not jira.get("domain"):
                    errors.append("Missing issue_tracker.jira.domain (required for api_token auth)")
                if not jira.get("env_email"):
                    errors.append("Missing issue_tracker.jira.env_email (required for api_token auth)")
                if not jira.get("env_token"):
                    errors.append("Missing issue_tracker.jira.env_token (required for api_token auth)")
            elif auth_strategy == "mcp":
                mcp_cfg = auth.get("mcp", {})
                if not mcp_cfg.get("atlassian_cloud_id"):
                    errors.append("Missing auth.mcp.atlassian_cloud_id (run /bug-configure to auto-detect)")
        elif it_type == "linear":
            linear = it.get("linear", {})
            if not linear.get("team"):
                errors.append("Missing issue_tracker.linear.team")
            if auth_strategy == "api_token" and not linear.get("env_token"):
                errors.append("Missing issue_tracker.linear.env_token")
        elif it_type == "github_issues":
            gh = it.get("github_issues", {})
            if not gh.get("repo"):
                errors.append("Missing issue_tracker.github_issues.repo")

    # Workspace repos — validate scan_mode
    repos = config.get("workspace", {}).get("repos", [])
    for i, r in enumerate(repos):
        if isinstance(r, dict):
            scan_mode = r.get("scan_mode", "local")
            if scan_mode not in ("local", "remote"):
                errors.append(f"workspace.repos[{i}].scan_mode must be 'local' or 'remote'")

    # Git host
    gh = config.get("git_host")
    if not gh:
        errors.append("Missing 'git_host' section")
    else:
        gh_type = gh.get("type")
        if gh_type not in ("github", "gitlab"):
            errors.append(f"Invalid git_host.type: '{gh_type}'. Must be: github, gitlab")

    # Guardrails
    gr = config.get("guardrails")
    if not gr:
        errors.append("Missing 'guardrails' section")
    else:
        # test_command can be at guardrails level OR per-repo in workspace.repos
        has_top_level_test = bool(gr.get("test_command"))
        has_per_repo_test = any(
            r.get("test_command") for r in config.get("workspace", {}).get("repos", [])
        )
        if not has_top_level_test and not has_per_repo_test:
            errors.append("Missing test_command: set guardrails.test_command or per-repo in workspace.repos")
        max_files = gr.get("max_files_changed", 10)
        if not isinstance(max_files, int) or max_files < 1:
            errors.append("guardrails.max_files_changed must be a positive integer")
        max_lines = gr.get("max_lines_changed", 500)
        if not isinstance(max_lines, int) or max_lines < 1:
            errors.append("guardrails.max_lines_changed must be a positive integer")

    # Teams (optional — per-project team config with separate notification channels)
    teams = config.get("teams", [])
    if teams:
        for i, team in enumerate(teams):
            if not isinstance(team, dict):
                errors.append(f"teams[{i}] must be a dict")
                continue
            if not team.get("project"):
                errors.append(f"teams[{i}].project is required")
            if not team.get("name"):
                errors.append(f"teams[{i}].name is required")
            # Validate team notifications
            team_notifs = team.get("notifications", [])
            for j, n in enumerate(team_notifs):
                if not isinstance(n, dict):
                    errors.append(f"teams[{i}].notifications[{j}] must be a dict")
                    continue
                n_type = n.get("type")
                if n_type not in ("slack", "teams", "google_chat"):
                    errors.append(f"teams[{i}].notifications[{j}].type '{n_type}' invalid")
                if not n.get("webhook_env"):
                    errors.append(f"teams[{i}].notifications[{j}].webhook_env is required")

    # Notifications — fallback (optional but validate if present)
    notifs = config.get("notifications", [])
    if notifs:
        for i, n in enumerate(notifs):
            if not isinstance(n, dict):
                errors.append(f"notifications[{i}] must be a dict")
                continue
            n_type = n.get("type")
            if n_type not in ("slack", "teams", "google_chat"):
                errors.append(f"notifications[{i}].type '{n_type}' invalid. Must be: slack, teams, google_chat")
            if not n.get("webhook_env"):
                errors.append(f"notifications[{i}].webhook_env is required")

    # Log sources (optional)
    logs = config.get("log_sources", [])
    if logs:
        for i, ls in enumerate(logs):
            if not isinstance(ls, dict):
                errors.append(f"log_sources[{i}] must be a dict")
                continue
            ls_type = ls.get("type")
            if ls_type not in ("gcp_logging", "datadog", "cloudwatch"):
                errors.append(f"log_sources[{i}].type '{ls_type}' invalid. Must be: gcp_logging, datadog, cloudwatch")

    return errors


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/config_loader.py [validate|show] [--path PATH]")
        sys.exit(1)

    command = sys.argv[1]
    path = None
    if "--path" in sys.argv:
        idx = sys.argv.index("--path")
        if idx + 1 < len(sys.argv):
            path = sys.argv[idx + 1]

    try:
        config = load_config(path)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    if command == "validate":
        errors = validate_config(config)
        if errors:
            print("VALIDATION FAILED:")
            for err in errors:
                print(f"  - {err}")
            sys.exit(1)
        else:
            print("VALIDATION PASSED")
            sys.exit(0)

    elif command == "show":
        print(json.dumps(config, indent=2, default=str))

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
