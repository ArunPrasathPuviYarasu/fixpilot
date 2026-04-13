#!/usr/bin/env python3
"""
Workspace bootstrapper for fixpilot.

For new users on fresh machines: discovers repos from an org, maps them to
Jira projects, clones the relevant ones, and builds knowledge profiles.

Usage:
    python3 scripts/workspace_bootstrap.py setup <org> <workspace_dir> [--project PROJ]
    python3 scripts/workspace_bootstrap.py map-projects <org> [--jira-project PROJ]
    python3 scripts/workspace_bootstrap.py clone-relevant <workspace_dir> [--path CONFIG_PATH]
    python3 scripts/workspace_bootstrap.py status [--path CONFIG_PATH]
"""

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from org_discovery import discover_github_repos, check_local_repos


def run(cmd: list, cwd: str = None, timeout: int = 120) -> tuple:
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, timeout=timeout)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


# ── Project-to-Repo Mapping ──────────────────────────────────

# Common patterns: Jira project key often appears in repo name, topics, or description
JIRA_PROJECT_REPO_HEURISTICS = {
    # Jira project key substrings that map to repo name patterns
    "naming": [
        # project key in repo name: LIS -> listing-products, listing-sync
        lambda project, repo_name: project.lower() in repo_name.lower(),
        # project abbreviation matches: SM -> social-marketing, social-posts
        lambda project, repo_name: any(
            word.startswith(c) for word in repo_name.lower().replace("-", " ").split()
            for c in [project.lower()[:2]]
        ),
    ],
}

# Known mappings for common patterns (expandable by users)
KNOWN_PROJECT_REPO_MAPS = {
    # These are examples — the real mapping comes from repo analysis
    # "LIS": ["listing-products", "listing-syndication", "listing-sync-pro"],
    # "SM": ["social-posts", "social-marketing"],
}


def map_jira_project_to_repos(project: str, repos: list) -> list:
    """Map a Jira project key to likely repos using heuristics.

    Scoring:
    - Repo name contains project key: +10
    - Repo description mentions project-related terms: +5
    - Repo has matching topic/label: +5
    - Language matches expected stack: +2
    """
    project_lower = project.lower()
    scored = []

    for repo in repos:
        score = 0
        reasons = []
        name = repo.get("name", "").lower()
        desc = (repo.get("description") or "").lower()

        # Direct name match: project key in repo name
        if project_lower in name:
            score += 10
            reasons.append(f"repo name contains '{project}'")

        # Known mappings
        if project.upper() in KNOWN_PROJECT_REPO_MAPS:
            if repo["name"] in KNOWN_PROJECT_REPO_MAPS[project.upper()]:
                score += 15
                reasons.append("known project-repo mapping")

        # Description contains project key
        if project_lower in desc:
            score += 5
            reasons.append("description mentions project")

        # Expanded keyword matching for common Jira project patterns
        project_keywords = _expand_project_keywords(project)
        for kw in project_keywords:
            if kw in name:
                score += 7
                reasons.append(f"repo name matches keyword '{kw}'")
                break
            if kw in desc:
                score += 3
                reasons.append(f"description matches keyword '{kw}'")
                break

        if score > 0:
            scored.append({
                "repo": repo,
                "score": score,
                "reasons": reasons,
            })

    # Sort by score descending
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored


def _expand_project_keywords(project: str) -> list:
    """Expand a Jira project key into likely repo name keywords.

    Examples:
        LIS -> [listing, lis]
        SM  -> [social, sm]
        AUTH -> [auth, authentication]
        BILL -> [billing, bill, payment]
    """
    key = project.lower()
    # Common abbreviation expansions
    expansions = {
        "lis": ["listing", "local-seo", "citation"],
        "sm": ["social", "social-post", "social-marketing"],
        "auth": ["auth", "authentication", "identity", "iam"],
        "bill": ["billing", "payment", "invoice"],
        "crm": ["crm", "customer", "contact"],
        "rep": ["reputation", "review"],
        "web": ["web", "website", "site"],
        "adv": ["advertising", "ads", "campaign"],
        "email": ["email", "mail", "newsletter"],
        "msg": ["messaging", "message", "chat"],
    }
    keywords = [key]
    if key in expansions:
        keywords.extend(expansions[key])
    return keywords


# ── Repo Cloning ──────────────────────────────────────────────

def clone_repo(repo_url: str, target_dir: str, branch: str = None) -> bool:
    """Clone a repo. Returns True on success."""
    target = Path(target_dir)
    if target.exists() and (target / ".git").exists():
        print(f"  Already cloned: {target_dir}")
        return True

    target.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["git", "clone"]
    if branch:
        cmd.extend(["--branch", branch])
    cmd.extend([repo_url, str(target)])

    print(f"  Cloning {repo_url} → {target_dir}...")
    code, out, err = run(cmd, timeout=300)
    if code != 0:
        print(f"  FAILED: {err[:200]}")
        return False
    print(f"  Done ({target_dir})")
    return True


def clone_relevant_repos(config: dict) -> dict:
    """Clone repos marked for local scanning that aren't cloned yet."""
    workspace_path = config.get("workspace", {}).get("path", ".")
    repos = config.get("workspace", {}).get("repos", [])
    results = {"cloned": [], "already_local": [], "remote_only": [], "failed": []}

    for repo_cfg in repos:
        name = repo_cfg.get("name", "")
        scan_mode = repo_cfg.get("scan_mode", "local")
        local_path = os.path.join(workspace_path, repo_cfg.get("path", name))
        git_remote = repo_cfg.get("git_remote", "")

        if scan_mode == "remote":
            results["remote_only"].append(name)
            continue

        if Path(local_path).exists() and (Path(local_path) / ".git").exists():
            results["already_local"].append(name)
            continue

        if not git_remote:
            print(f"  Skipping {name}: no git_remote configured")
            results["failed"].append(name)
            continue

        branch = repo_cfg.get("base_branch")
        if clone_repo(git_remote, local_path, branch):
            results["cloned"].append(name)
        else:
            results["failed"].append(name)

    return results


# ── Full Setup Flow ───────────────────────────────────────────

def full_setup(org: str, workspace_dir: str, jira_project: str = None) -> dict:
    """Complete workspace bootstrap: discover → map → clone → knowledge.

    Returns setup summary dict.
    """
    workspace = Path(workspace_dir)
    workspace.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"  FixPilot — Workspace Bootstrap")
    print(f"  Org: {org} | Workspace: {workspace_dir}")
    if jira_project:
        print(f"  Jira Project: {jira_project}")
    print(f"{'='*60}\n")

    # Step 1: Discover repos from org
    print("Step 1: Discovering repos from GitHub org...")
    all_repos = discover_github_repos(org)
    print(f"  Found {len(all_repos)} repos in {org}\n")

    # Step 2: Map to Jira project (if provided)
    repos_to_clone = all_repos
    if jira_project:
        print(f"Step 2: Mapping repos to Jira project '{jira_project}'...")
        mapped = map_jira_project_to_repos(jira_project, all_repos)
        if mapped:
            repos_to_clone = [m["repo"] for m in mapped]
            print(f"  Matched {len(repos_to_clone)} repos:")
            for m in mapped:
                print(f"    [{m['score']:2d}] {m['repo']['name']} — {', '.join(m['reasons'])}")
        else:
            print(f"  No repos matched project '{jira_project}'. Cloning top 10 by activity.")
            repos_to_clone = all_repos[:10]
        print()
    else:
        # No project filter — clone top 10 most active
        repos_to_clone = all_repos[:10]
        print(f"Step 2: No Jira project specified. Using top {len(repos_to_clone)} most active repos.\n")

    # Step 3: Clone repos
    print(f"Step 3: Cloning {len(repos_to_clone)} repos...")
    cloned = []
    failed = []
    for repo in repos_to_clone:
        target = str(workspace / repo["name"])
        success = clone_repo(repo["clone_url"], target)
        if success:
            cloned.append(repo)
        else:
            failed.append(repo)
    print(f"  Cloned: {len(cloned)}, Failed: {len(failed)}\n")

    # Step 4: Check local status
    print("Step 4: Checking local repo status...")
    all_repos_with_local = check_local_repos(str(workspace), all_repos)
    local_count = sum(1 for r in all_repos_with_local if r.get("local"))
    remote_count = sum(1 for r in all_repos_with_local if not r.get("local"))
    print(f"  Local: {local_count}, Remote: {remote_count}\n")

    # Step 5: Build workspace config entries
    print("Step 5: Building workspace config...")
    repo_configs = []
    for repo in repos_to_clone:
        local_path = workspace / repo["name"]
        is_local = local_path.exists() and (local_path / ".git").exists()
        repo_configs.append({
            "name": repo["name"],
            "path": repo["name"],
            "scan_mode": "local" if is_local else "remote",
            "git_remote": repo.get("clone_url", ""),
            "base_branch": "main",  # will be refined by knowledge builder
            "language": repo.get("language", ""),
            "test_command": repo.get("test_command", ""),
            "build_command": repo.get("build_command", ""),
        })
    print(f"  Generated config for {len(repo_configs)} repos\n")

    # Write discovered repos
    state_dir = Path(".claude/fixpilot")
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "discovered-repos.json").write_text(json.dumps(all_repos, indent=2))
    (state_dir / "workspace-repos.json").write_text(json.dumps(repo_configs, indent=2))

    summary = {
        "org": org,
        "workspace_dir": str(workspace),
        "jira_project": jira_project,
        "total_discovered": len(all_repos),
        "repos_cloned": len(cloned),
        "repos_failed": len(failed),
        "repos_remote": remote_count,
        "repo_configs": repo_configs,
    }

    print(f"{'='*60}")
    print(f"  Bootstrap Complete!")
    print(f"  Discovered: {len(all_repos)} repos")
    print(f"  Cloned: {len(cloned)} repos to {workspace_dir}")
    print(f"  Remote: {remote_count} repos (scan via API)")
    print(f"{'='*60}\n")
    print("Next: Run repo knowledge builder to analyze each repo:")
    print(f"  python3 scripts/repo_knowledge.py analyze-all\n")

    return summary


def show_status(config: dict):
    """Show current workspace status."""
    workspace_path = config.get("workspace", {}).get("path", ".")
    repos = config.get("workspace", {}).get("repos", [])

    print(f"\nWorkspace: {workspace_path}")
    print(f"Repos configured: {len(repos)}\n")

    local = 0
    remote = 0
    missing = 0

    for r in repos:
        name = r.get("name", "?")
        mode = r.get("scan_mode", "local")
        path = os.path.join(workspace_path, r.get("path", name))
        exists = Path(path).exists() and (Path(path) / ".git").exists()

        if mode == "remote":
            status = "REMOTE"
            remote += 1
        elif exists:
            status = "LOCAL "
            local += 1
        else:
            status = "MISSING"
            missing += 1

        lang = r.get("language", "")
        test_cmd = r.get("test_command", "not set")
        print(f"  [{status}] {name:<25} {lang:<12} test: {test_cmd}")

    print(f"\nLocal: {local} | Remote: {remote} | Missing: {missing}")
    if missing > 0:
        print("Run: python3 scripts/workspace_bootstrap.py clone-relevant to clone missing repos")


# ── Main ──────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python3 scripts/workspace_bootstrap.py setup <org> <workspace_dir> [--project PROJ]")
        print("  python3 scripts/workspace_bootstrap.py map-projects <org> [--jira-project PROJ]")
        print("  python3 scripts/workspace_bootstrap.py clone-relevant [--path CONFIG_PATH]")
        print("  python3 scripts/workspace_bootstrap.py status [--path CONFIG_PATH]")
        sys.exit(1)

    command = sys.argv[1]

    if command == "setup":
        if len(sys.argv) < 4:
            print("Usage: python3 scripts/workspace_bootstrap.py setup <org> <workspace_dir> [--project PROJ]")
            sys.exit(1)
        org = sys.argv[2]
        workspace_dir = sys.argv[3]
        project = None
        if "--project" in sys.argv:
            project = sys.argv[sys.argv.index("--project") + 1]
        full_setup(org, workspace_dir, project)

    elif command == "map-projects":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/workspace_bootstrap.py map-projects <org> [--jira-project PROJ]")
            sys.exit(1)
        org = sys.argv[2]
        project = None
        if "--jira-project" in sys.argv:
            project = sys.argv[sys.argv.index("--jira-project") + 1]
        repos = discover_github_repos(org)
        if project:
            mapped = map_jira_project_to_repos(project, repos)
            print(f"Repos matching Jira project '{project}':")
            for m in mapped:
                print(f"  [{m['score']:2d}] {m['repo']['name']} — {', '.join(m['reasons'])}")
        else:
            print(f"Found {len(repos)} repos in {org}. Use --jira-project to filter.")

    elif command == "clone-relevant":
        path = None
        if "--path" in sys.argv:
            path = sys.argv[sys.argv.index("--path") + 1]
        from config_loader import load_config
        config = load_config(path)
        results = clone_relevant_repos(config)
        print(f"\nCloned: {len(results['cloned'])}")
        print(f"Already local: {len(results['already_local'])}")
        print(f"Remote only: {len(results['remote_only'])}")
        print(f"Failed: {len(results['failed'])}")

    elif command == "status":
        path = None
        if "--path" in sys.argv:
            path = sys.argv[sys.argv.index("--path") + 1]
        from config_loader import load_config
        config = load_config(path)
        show_status(config)

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
