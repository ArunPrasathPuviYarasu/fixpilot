#!/usr/bin/env python3
"""
Safety guardrails for fixpilot.

Pre-flight checks (before attempting fix):
    python3 scripts/guardrails.py pre-flight <ISSUE_KEY> [--path CONFIG_PATH]

Post-fix checks (before creating PR):
    python3 scripts/guardrails.py post-fix <ISSUE_KEY> [--path CONFIG_PATH]
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config_loader import load_config


def run_cmd(cmd: str, timeout: int = 120) -> tuple:
    """Run a shell command. Returns (returncode, stdout, stderr)."""
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    return result.returncode, result.stdout, result.stderr


def check_clean_tree() -> tuple:
    """Check that tracked files have no uncommitted changes (untracked files are OK)."""
    code, stdout, _ = run_cmd("git status --porcelain")
    if code != 0:
        return False, "Failed to run git status"
    # Only flag modified/deleted tracked files (M, D, R, C prefixes), not untracked (??)
    dirty_lines = [line for line in stdout.strip().split("\n") if line and not line.startswith("??")]
    if dirty_lines:
        return False, f"Tracked files have uncommitted changes:\n" + "\n".join(dirty_lines)
    return True, "No uncommitted changes to tracked files"


def check_correct_branch(config: dict) -> tuple:
    """Check that we're on the configured base branch."""
    base = config.get("git_host", {}).get("base_branch", "main")
    code, stdout, _ = run_cmd("git branch --show-current")
    if code != 0:
        return False, "Failed to determine current branch"
    current = stdout.strip()
    if current != base:
        return False, f"Not on base branch. Current: {current}, Expected: {base}"
    return True, f"On base branch: {base}"


def check_branch_up_to_date(config: dict) -> tuple:
    """Check that base branch is up to date with remote. Skips if no remote configured."""
    base = config.get("git_host", {}).get("base_branch", "main")
    # Check if remote exists
    code, _, _ = run_cmd("git remote get-url origin")
    if code != 0:
        return True, "No remote 'origin' configured — skipping remote check"
    code, _, _ = run_cmd(f"git fetch origin {base}")
    if code != 0:
        return True, f"Could not fetch origin/{base} — skipping remote check (offline or branch doesn't exist)"
    code, stdout, _ = run_cmd(f"git rev-list HEAD..origin/{base} --count")
    if code != 0:
        return True, "Could not compare with remote — skipping"
    behind = int(stdout.strip()) if stdout.strip().isdigit() else 0
    if behind > 0:
        return False, f"Base branch is {behind} commits behind origin/{base}. Pull first."
    return True, "Base branch is up to date"


def check_no_concurrent_branches() -> tuple:
    """Check that no other fixpilot fix branches exist."""
    code, stdout, _ = run_cmd("git branch --list 'fix/fixpilot/*'")
    if code != 0:
        return False, "Failed to list branches"
    branches = [b.strip() for b in stdout.strip().split("\n") if b.strip()]
    if branches:
        return False, f"Concurrent fix branches exist: {', '.join(branches)}. Clean up first."
    return True, "No concurrent fix branches"


def check_diff_limits(config: dict) -> tuple:
    """Check that the diff is within configured limits."""
    guardrails = config.get("guardrails", {})
    max_files = guardrails.get("max_files_changed", 10)
    max_lines = guardrails.get("max_lines_changed", 500)

    code, stdout, _ = run_cmd("git diff --cached --stat")
    if code != 0:
        return False, "Failed to get diff stats"

    # Count files
    lines = stdout.strip().split("\n")
    # Last line is summary like " 3 files changed, 10 insertions(+), 2 deletions(-)"
    file_count = 0
    line_count = 0
    if lines:
        summary = lines[-1]
        file_match = re.search(r"(\d+) files? changed", summary)
        ins_match = re.search(r"(\d+) insertions?", summary)
        del_match = re.search(r"(\d+) deletions?", summary)
        file_count = int(file_match.group(1)) if file_match else 0
        insertions = int(ins_match.group(1)) if ins_match else 0
        deletions = int(del_match.group(1)) if del_match else 0
        line_count = insertions + deletions

    errors = []
    if file_count > max_files:
        errors.append(f"Files changed: {file_count} (limit: {max_files})")
    if line_count > max_lines:
        errors.append(f"Lines changed: {line_count} (limit: {max_lines})")

    if errors:
        return False, "Diff exceeds limits:\n  " + "\n  ".join(errors)
    return True, f"Diff within limits: {file_count} files, {line_count} lines"


def check_excluded_paths(config: dict) -> tuple:
    """Check that no excluded paths were modified."""
    excluded = config.get("guardrails", {}).get("excluded_paths", [])
    if not excluded:
        return True, "No excluded paths configured"

    code, stdout, _ = run_cmd("git diff --cached --name-only")
    if code != 0:
        return False, "Failed to get changed files"

    changed_files = [f.strip() for f in stdout.strip().split("\n") if f.strip()]
    violations = []
    for f in changed_files:
        for pattern in excluded:
            # Simple glob matching
            pattern_clean = pattern.rstrip("/")
            if f.startswith(pattern_clean) or f.endswith(pattern_clean):
                violations.append(f"  {f} matches excluded pattern: {pattern}")

    if violations:
        return False, "Modified excluded paths:\n" + "\n".join(violations)
    return True, "No excluded paths modified"


def check_no_secrets() -> tuple:
    """Scan staged changes for potential secrets."""
    code, stdout, _ = run_cmd("git diff --cached")
    if code != 0:
        return False, "Failed to get staged diff"

    secret_patterns = [
        (r'(?i)(password|passwd|secret)\s*[=:]\s*["\'][^"\']{8,}', "Potential password/secret"),
        (r'(?i)api[_-]?key\s*[=:]\s*["\'][^"\']{16,}', "Potential API key"),
        (r'AKIA[0-9A-Z]{16}', "AWS Access Key ID"),
        (r'(?i)bearer\s+[a-zA-Z0-9\-_.]{20,}', "Bearer token"),
        (r'-----BEGIN (?:RSA |EC )?PRIVATE KEY-----', "Private key"),
    ]

    # Only check added lines
    added_lines = [line for line in stdout.split("\n") if line.startswith("+") and not line.startswith("+++")]

    findings = []
    for line in added_lines:
        for pattern, description in secret_patterns:
            if re.search(pattern, line):
                # Truncate the line for safety
                safe_line = line[:80] + "..." if len(line) > 80 else line
                findings.append(f"  {description}: {safe_line}")
                break  # One finding per line is enough

    if findings:
        return False, "Potential secrets detected in staged changes:\n" + "\n".join(findings)
    return True, "No secrets detected"


def run_command_check(label: str, command: str) -> tuple:
    """Run a configured command (build, test, lint) and check result."""
    if not command:
        return True, f"{label}: skipped (not configured)"

    print(f"Running {label}: {command}")
    code, stdout, stderr = run_cmd(command, timeout=300)
    if code != 0:
        output = stderr or stdout
        # Truncate long output
        if len(output) > 2000:
            output = output[:2000] + "\n...(truncated)"
        return False, f"{label} FAILED (exit code {code}):\n{output}"
    return True, f"{label}: PASSED"


def pre_flight(issue_key: str, config: dict) -> list:
    """Run all pre-flight checks. Returns list of (passed, message) tuples."""
    results = []
    results.append(("clean_tree", *check_clean_tree()))
    results.append(("correct_branch", *check_correct_branch(config)))
    results.append(("up_to_date", *check_branch_up_to_date(config)))
    results.append(("no_concurrent", *check_no_concurrent_branches()))
    return results


def post_fix(issue_key: str, config: dict) -> list:
    """Run all post-fix checks. Returns list of (name, passed, message) tuples."""
    guardrails = config.get("guardrails", {})
    results = []

    results.append(("diff_limits", *check_diff_limits(config)))
    results.append(("excluded_paths", *check_excluded_paths(config)))
    results.append(("no_secrets", *check_no_secrets()))

    # Build
    build_cmd = guardrails.get("build_command", "")
    results.append(("build", *run_command_check("Build", build_cmd)))

    # Test
    if guardrails.get("require_tests_pass", True):
        test_cmd = guardrails.get("test_command", "")
        results.append(("test", *run_command_check("Test", test_cmd)))

    # Lint
    lint_cmd = guardrails.get("lint_command", "")
    if lint_cmd:
        results.append(("lint", *run_command_check("Lint", lint_cmd)))

    return results


def main():
    if len(sys.argv) < 3:
        print("Usage: python3 scripts/guardrails.py [pre-flight|post-fix] <ISSUE_KEY> [--path CONFIG_PATH]")
        sys.exit(1)

    command = sys.argv[1]
    issue_key = sys.argv[2]

    path = None
    if "--path" in sys.argv:
        idx = sys.argv.index("--path")
        if idx + 1 < len(sys.argv):
            path = sys.argv[idx + 1]

    config = load_config(path)

    if command == "pre-flight":
        results = pre_flight(issue_key, config)
    elif command == "post-fix":
        results = post_fix(issue_key, config)
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)

    # Print results
    all_passed = True
    print(f"\n{'='*60}")
    print(f"GUARDRAIL REPORT: {command} — {issue_key}")
    print(f"{'='*60}\n")

    for name, passed, message in results:
        status = "PASS" if passed else "FAIL"
        icon = "+" if passed else "!"
        print(f"[{icon}] {name}: {status}")
        if not passed:
            all_passed = False
            for line in message.split("\n"):
                print(f"    {line}")
        print()

    print(f"{'='*60}")
    if all_passed:
        print("RESULT: ALL CHECKS PASSED")
        sys.exit(0)
    else:
        print("RESULT: CHECKS FAILED — aborting")
        sys.exit(1)


if __name__ == "__main__":
    main()
