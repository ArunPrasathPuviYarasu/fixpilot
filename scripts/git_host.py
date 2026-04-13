#!/usr/bin/env python3
"""
Git host adapters for fixpilot.

Handles PR/MR creation on GitHub (via gh CLI) and GitLab (via glab CLI).

Usage:
    python3 scripts/git_host.py create-pr <branch> <title> <body_file> [--path CONFIG_PATH]
    python3 scripts/git_host.py test-connection [--path CONFIG_PATH]
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config_loader import load_config


class GitHostAdapter:
    """Base class for git host adapters."""

    def create_pr(self, branch: str, title: str, body: str, config: dict) -> str:
        raise NotImplementedError

    def test_connection(self, config: dict) -> bool:
        raise NotImplementedError


class GitHubHost(GitHostAdapter):
    """GitHub PR creation via gh CLI."""

    def create_pr(self, branch: str, title: str, body: str, config: dict) -> str:
        gh_cfg = config.get("git_host", {})
        base = gh_cfg.get("base_branch", "main")
        labels = gh_cfg.get("pr_labels", [])
        reviewers = gh_cfg.get("pr_reviewers", [])

        cmd = ["gh", "pr", "create", "--title", title, "--body", body, "--base", base, "--head", branch]

        for label in labels:
            cmd.extend(["--label", label])
        for reviewer in reviewers:
            cmd.extend(["--reviewer", reviewer.lstrip("@")])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise RuntimeError(f"gh pr create failed: {result.stderr}")

        # gh pr create outputs the PR URL
        pr_url = result.stdout.strip()
        return pr_url

    def test_connection(self, config: dict) -> bool:
        result = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True, timeout=10)
        return result.returncode == 0


class GitLabHost(GitHostAdapter):
    """GitLab MR creation via glab CLI."""

    def create_pr(self, branch: str, title: str, body: str, config: dict) -> str:
        gh_cfg = config.get("git_host", {})
        base = gh_cfg.get("base_branch", "main")
        labels = gh_cfg.get("pr_labels", [])

        cmd = ["glab", "mr", "create", "--title", title, "--description", body, "--target-branch", base, "--source-branch", branch]

        if labels:
            cmd.extend(["--label", ",".join(labels)])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise RuntimeError(f"glab mr create failed: {result.stderr}")

        return result.stdout.strip()

    def test_connection(self, config: dict) -> bool:
        result = subprocess.run(["glab", "auth", "status"], capture_output=True, text=True, timeout=10)
        return result.returncode == 0


ADAPTERS = {
    "github": GitHubHost,
    "gitlab": GitLabHost,
}


def get_adapter(config: dict) -> GitHostAdapter:
    host_type = config.get("git_host", {}).get("type", "github")
    adapter_cls = ADAPTERS.get(host_type)
    if not adapter_cls:
        raise ValueError(f"Unknown git host type: {host_type}")
    return adapter_cls()


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/git_host.py [create-pr|test-connection] [args...] [--path CONFIG_PATH]")
        sys.exit(1)

    command = sys.argv[1]
    path = None
    if "--path" in sys.argv:
        idx = sys.argv.index("--path")
        if idx + 1 < len(sys.argv):
            path = sys.argv[idx + 1]

    config = load_config(path)
    adapter = get_adapter(config)

    if command == "create-pr":
        if len(sys.argv) < 5:
            print("Usage: python3 scripts/git_host.py create-pr <branch> <title> <body_file>")
            sys.exit(1)
        branch = sys.argv[2]
        title = sys.argv[3]
        body_file = sys.argv[4]
        body = Path(body_file).read_text()
        pr_url = adapter.create_pr(branch, title, body, config)
        print(f"PR created: {pr_url}")

    elif command == "test-connection":
        success = adapter.test_connection(config)
        host_type = config.get("git_host", {}).get("type", "github")
        if success:
            print(f"CONNECTION OK: {host_type}")
        else:
            print(f"CONNECTION FAILED: {host_type}")
            sys.exit(1)

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
