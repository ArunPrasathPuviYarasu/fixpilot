#!/usr/bin/env python3
"""
Remote code scanner for fixpilot.

Searches code in repos that are NOT cloned locally, using GitHub/GitLab APIs.
Falls back to shallow clone if API search is insufficient.

Usage:
    python3 scripts/remote_scanner.py search-code <repo> <query>
    python3 scripts/remote_scanner.py read-file <repo> <file_path> [--ref main]
    python3 scripts/remote_scanner.py shallow-clone <repo> <target_dir>
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


class RemoteScanner:
    """Base class for remote code scanning."""

    def search_code(self, repo: str, query: str) -> list:
        raise NotImplementedError

    def read_file(self, repo: str, file_path: str, ref: str = "HEAD") -> str:
        raise NotImplementedError

    def shallow_clone(self, repo: str, target_dir: str, branch: str = None) -> str:
        raise NotImplementedError


class GitHubRemoteScanner(RemoteScanner):
    """Remote scanning via gh CLI and GitHub API."""

    def search_code(self, repo: str, query: str) -> list:
        """Search code in a GitHub repo using the code search API."""
        try:
            output = subprocess.run(
                ["gh", "api", f"/search/code?q={query}+repo:{repo}", "--jq",
                 '.items[] | {path: .path, score: .score, url: .html_url}'],
                capture_output=True, text=True, timeout=15,
            )
            if output.returncode != 0:
                return []

            results = []
            for line in output.stdout.strip().split("\n"):
                if line.strip():
                    try:
                        results.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
            return results
        except Exception as e:
            print(f"Code search failed: {e}", file=sys.stderr)
            return []

    def search_code_grep(self, repo: str, pattern: str, ref: str = "HEAD") -> list:
        """Search code using gh api for more precise grep-like results."""
        try:
            # Use the git grep equivalent via API
            output = subprocess.run(
                ["gh", "api", f"/repos/{repo}/git/trees/{ref}?recursive=1",
                 "--jq", '.tree[] | select(.type == "blob") | .path'],
                capture_output=True, text=True, timeout=30,
            )
            if output.returncode != 0:
                return []

            # Filter paths that might be relevant
            all_paths = output.stdout.strip().split("\n")
            return [p for p in all_paths if p.strip()]
        except Exception:
            return []

    def read_file(self, repo: str, file_path: str, ref: str = "HEAD") -> str:
        """Read a file from a GitHub repo without cloning."""
        try:
            output = subprocess.run(
                ["gh", "api", f"/repos/{repo}/contents/{file_path}?ref={ref}",
                 "--jq", ".content"],
                capture_output=True, text=True, timeout=15,
            )
            if output.returncode != 0:
                return ""

            import base64
            content = output.stdout.strip()
            # GitHub returns base64-encoded content
            try:
                decoded = base64.b64decode(content).decode("utf-8")
                return decoded
            except Exception:
                return content
        except Exception as e:
            print(f"Read file failed: {e}", file=sys.stderr)
            return ""

    def shallow_clone(self, repo: str, target_dir: str, branch: str = None) -> str:
        """Shallow clone a repo (depth=1) for local analysis."""
        clone_url = f"https://github.com/{repo}.git"
        cmd = ["git", "clone", "--depth", "1"]
        if branch:
            cmd.extend(["--branch", branch])
        cmd.extend([clone_url, target_dir])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(f"Shallow clone failed: {result.stderr}")
        return target_dir

    def list_recent_changes(self, repo: str, path: str = "", days: int = 30) -> list:
        """List recently changed files in a repo path."""
        try:
            output = subprocess.run(
                ["gh", "api", f"/repos/{repo}/commits?path={path}&per_page=30",
                 "--jq", '.[].files[]?.filename'],
                capture_output=True, text=True, timeout=15,
            )
            if output.returncode != 0:
                return []
            files = list(set(output.stdout.strip().split("\n")))
            return [f for f in files if f.strip()]
        except Exception:
            return []


class GitLabRemoteScanner(RemoteScanner):
    """Remote scanning via glab CLI and GitLab API."""

    def search_code(self, repo: str, query: str) -> list:
        try:
            output = subprocess.run(
                ["glab", "api", f"/projects/{repo}/search?scope=blobs&search={query}"],
                capture_output=True, text=True, timeout=15,
            )
            if output.returncode != 0:
                return []
            results = json.loads(output.stdout) if output.stdout.strip() else []
            return [{"path": r.get("filename"), "url": ""} for r in results]
        except Exception:
            return []

    def read_file(self, repo: str, file_path: str, ref: str = "HEAD") -> str:
        try:
            import urllib.parse
            encoded_path = urllib.parse.quote(file_path, safe="")
            output = subprocess.run(
                ["glab", "api", f"/projects/{repo}/repository/files/{encoded_path}/raw?ref={ref}"],
                capture_output=True, text=True, timeout=15,
            )
            return output.stdout if output.returncode == 0 else ""
        except Exception:
            return ""

    def shallow_clone(self, repo: str, target_dir: str, branch: str = None) -> str:
        # For GitLab, repo is typically the project ID or path
        clone_url = f"https://gitlab.com/{repo}.git"
        cmd = ["git", "clone", "--depth", "1"]
        if branch:
            cmd.extend(["--branch", branch])
        cmd.extend([clone_url, target_dir])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(f"Shallow clone failed: {result.stderr}")
        return target_dir


SCANNERS = {
    "github": GitHubRemoteScanner,
    "gitlab": GitLabRemoteScanner,
}


def get_scanner(host_type: str = "github") -> RemoteScanner:
    cls = SCANNERS.get(host_type)
    if not cls:
        raise ValueError(f"Unknown host type: {host_type}")
    return cls()


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/remote_scanner.py [search-code|read-file|shallow-clone] <args>")
        sys.exit(1)

    command = sys.argv[1]
    host_type = "github"  # default
    if "--host" in sys.argv:
        idx = sys.argv.index("--host")
        host_type = sys.argv[idx + 1]

    scanner = get_scanner(host_type)

    if command == "search-code":
        if len(sys.argv) < 4:
            print("Usage: python3 scripts/remote_scanner.py search-code <owner/repo> <query>")
            sys.exit(1)
        repo = sys.argv[2]
        query = sys.argv[3]
        results = scanner.search_code(repo, query)
        print(json.dumps(results, indent=2))

    elif command == "read-file":
        if len(sys.argv) < 4:
            print("Usage: python3 scripts/remote_scanner.py read-file <owner/repo> <file_path> [--ref main]")
            sys.exit(1)
        repo = sys.argv[2]
        file_path = sys.argv[3]
        ref = "HEAD"
        if "--ref" in sys.argv:
            ref = sys.argv[sys.argv.index("--ref") + 1]
        content = scanner.read_file(repo, file_path, ref)
        print(content)

    elif command == "shallow-clone":
        if len(sys.argv) < 4:
            print("Usage: python3 scripts/remote_scanner.py shallow-clone <owner/repo> <target_dir>")
            sys.exit(1)
        repo = sys.argv[2]
        target_dir = sys.argv[3]
        branch = None
        if "--branch" in sys.argv:
            branch = sys.argv[sys.argv.index("--branch") + 1]
        path = scanner.shallow_clone(repo, target_dir, branch)
        print(f"Cloned to: {path}")

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
