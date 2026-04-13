#!/usr/bin/env python3
"""
Organization repo discovery for fixpilot.

Auto-discovers repos from a GitHub org or GitLab group.
Supports both local (cloned) and remote (API-only) scanning.

Usage:
    python3 scripts/org_discovery.py discover-github <org> [--language go,python,typescript]
    python3 scripts/org_discovery.py discover-gitlab <group_id> [--language go,python,typescript]
    python3 scripts/org_discovery.py check-local <workspace_path>
"""

import json
import os
import subprocess
import sys
from pathlib import Path


def run_gh(args: list, timeout: int = 30) -> str:
    result = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        raise RuntimeError(f"gh failed: {result.stderr}")
    return result.stdout


def discover_github_repos(org: str, languages: list = None) -> list:
    """Discover repos from a GitHub org via gh CLI."""
    output = run_gh([
        "repo", "list", org,
        "--json", "name,url,primaryLanguage,isArchived,pushedAt,description",
        "--limit", "200",
        "--no-archived",
    ])
    repos = json.loads(output) if output.strip() else []

    # Filter by language if specified
    if languages:
        lang_lower = [l.lower() for l in languages]
        repos = [r for r in repos if (r.get("primaryLanguage") or {}).get("name", "").lower() in lang_lower]

    # Sort by most recently pushed
    repos.sort(key=lambda r: r.get("pushedAt", ""), reverse=True)

    result = []
    for r in repos:
        lang = (r.get("primaryLanguage") or {}).get("name", "")
        result.append({
            "name": r["name"],
            "url": r["url"],
            "clone_url": f"https://github.com/{org}/{r['name']}.git",
            "language": lang,
            "description": r.get("description", ""),
            "last_pushed": r.get("pushedAt", ""),
            "test_command": _infer_test_command(lang),
            "build_command": _infer_build_command(lang),
        })
    return result


def discover_gitlab_repos(group_id: str, languages: list = None) -> list:
    """Discover repos from a GitLab group via glab CLI."""
    result = subprocess.run(
        ["glab", "api", f"/groups/{group_id}/projects", "--paginate"],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"glab failed: {result.stderr}")

    projects = json.loads(result.stdout) if result.stdout.strip() else []
    repos = []
    for p in projects:
        if p.get("archived"):
            continue
        repos.append({
            "name": p["path"],
            "url": p.get("web_url", ""),
            "clone_url": p.get("http_url_to_repo", ""),
            "language": "",  # GitLab doesn't return language in list
            "description": p.get("description", ""),
            "last_pushed": p.get("last_activity_at", ""),
            "test_command": "",
            "build_command": "",
        })
    return repos


def check_local_repos(workspace_path: str, discovered_repos: list) -> list:
    """Check which discovered repos are cloned locally and which need remote scanning."""
    workspace = Path(workspace_path)
    for repo in discovered_repos:
        local_path = workspace / repo["name"]
        if local_path.is_dir() and (local_path / ".git").is_dir():
            repo["local"] = True
            repo["local_path"] = str(local_path)
        else:
            repo["local"] = False
            repo["local_path"] = None
    return discovered_repos


def _infer_test_command(language: str) -> str:
    lang = language.lower() if language else ""
    if lang == "go":
        return "go test -mod=vendor ./..."
    elif lang in ("python", "jupyter notebook"):
        return "python -m pytest"
    elif lang in ("typescript", "javascript"):
        return "npm test"
    elif lang == "java":
        return "mvn test"
    elif lang == "ruby":
        return "bundle exec rspec"
    return ""


def _infer_build_command(language: str) -> str:
    lang = language.lower() if language else ""
    if lang == "go":
        return "go build -mod=vendor ./..."
    elif lang in ("typescript", "javascript"):
        return "npm run build"
    elif lang == "java":
        return "mvn compile"
    return ""


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/org_discovery.py [discover-github|discover-gitlab|check-local] <args>")
        sys.exit(1)

    command = sys.argv[1]

    languages = None
    if "--language" in sys.argv:
        idx = sys.argv.index("--language")
        if idx + 1 < len(sys.argv):
            languages = [l.strip() for l in sys.argv[idx + 1].split(",")]

    if command == "discover-github":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/org_discovery.py discover-github <org>")
            sys.exit(1)
        org = sys.argv[2]
        repos = discover_github_repos(org, languages)

        output_dir = Path(".claude/fixpilot")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "discovered-repos.json"
        output_path.write_text(json.dumps(repos, indent=2))

        print(f"Discovered {len(repos)} repos from {org}:")
        for r in repos:
            lang = f" [{r['language']}]" if r['language'] else ""
            print(f"  - {r['name']}{lang}: {r['description'][:60] if r['description'] else 'no description'}")
        print(f"\nWritten to {output_path}")

    elif command == "discover-gitlab":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/org_discovery.py discover-gitlab <group_id>")
            sys.exit(1)
        group_id = sys.argv[2]
        repos = discover_gitlab_repos(group_id, languages)

        output_dir = Path(".claude/fixpilot")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "discovered-repos.json"
        output_path.write_text(json.dumps(repos, indent=2))
        print(f"Discovered {len(repos)} repos. Written to {output_path}")

    elif command == "check-local":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/org_discovery.py check-local <workspace_path>")
            sys.exit(1)
        workspace_path = sys.argv[2]
        discovered_path = Path(".claude/fixpilot/discovered-repos.json")
        if not discovered_path.exists():
            print("No discovered repos. Run discover-github or discover-gitlab first.")
            sys.exit(1)
        repos = json.loads(discovered_path.read_text())
        repos = check_local_repos(workspace_path, repos)
        discovered_path.write_text(json.dumps(repos, indent=2))

        local_count = sum(1 for r in repos if r["local"])
        remote_count = sum(1 for r in repos if not r["local"])
        print(f"Local: {local_count} repos, Remote: {remote_count} repos")
        for r in repos:
            status = "LOCAL" if r["local"] else "REMOTE"
            print(f"  [{status}] {r['name']}")

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
