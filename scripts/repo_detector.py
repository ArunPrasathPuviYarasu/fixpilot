#!/usr/bin/env python3
"""
Repo detection for fixpilot.

Analyzes a bug's description, stack traces, and labels to determine which
repo in the workspace it belongs to.

Usage:
    python3 scripts/repo_detector.py detect <ISSUE_KEY> [--path CONFIG_PATH]
    python3 scripts/repo_detector.py list-repos [--path CONFIG_PATH]
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config_loader import load_config


# Heuristic signals for repo detection
REPO_SIGNALS = {
    # File path patterns that indicate a specific technology/repo
    "go_patterns": [
        r"\.go:\d+",              # file.go:123
        r"internal/",             # Go internal packages
        r"vendor/",               # Go vendor dir
        r"go\.mod",
        r"goroutine \d+",        # Go stack traces
    ],
    "python_patterns": [
        r"\.py:\d+",             # file.py:123
        r"\.py\", line \d+",     # Python traceback format
        r"Traceback \(most recent call last\)",
        r"flask\.",
        r"django\.",
    ],
    "angular_patterns": [
        r"\.ts:\d+",             # file.ts:123
        r"\.component\.ts",
        r"\.module\.ts",
        r"angular",
        r"nx ",
        r"node_modules/",
    ],
}


def extract_file_paths(text: str) -> list:
    """Extract file paths from bug description/stack traces."""
    patterns = [
        r'(?:[\w/.-]+\.(?:go|py|ts|js|tsx|jsx))(?::\d+)?',  # file.ext:line
        r'internal/[\w/.-]+',                                   # Go internal paths
        r'src/[\w/.-]+',                                        # src/ paths
        r'app/[\w/.-]+',                                        # app/ paths
    ]
    paths = set()
    for pattern in patterns:
        matches = re.findall(pattern, text)
        paths.update(matches)
    return list(paths)


def extract_service_names(text: str) -> list:
    """Extract service/component names from bug description."""
    patterns = [
        r'(?:service|component|module)[:\s]+(\w[\w-]*)',
        r'(?:in|from|at)\s+(\w[\w-]*(?:Service|Handler|Controller|Server))',
    ]
    names = set()
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        names.update(m.lower() for m in matches)
    return list(names)


def search_repos_for_file(workspace_path: str, repos: list, file_path: str) -> list:
    """Search which repos contain a given file path."""
    matches = []
    # Strip line number
    clean_path = re.sub(r':\d+$', '', file_path)

    for repo in repos:
        repo_path = os.path.join(workspace_path, repo["path"])
        if not os.path.isdir(repo_path):
            continue

        # Check if file exists in repo
        full_path = os.path.join(repo_path, clean_path)
        if os.path.exists(full_path):
            matches.append(repo["name"])
            continue

        # Try git ls-files for fast indexed search
        try:
            result = subprocess.run(
                ["git", "ls-files", f"*{clean_path}"],
                capture_output=True, text=True, timeout=5, cwd=repo_path,
            )
            if result.returncode == 0 and result.stdout.strip():
                matches.append(repo["name"])
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass

    return matches


def detect_repo(issue_data: dict, config: dict) -> dict:
    """Detect which repo a bug belongs to.

    Returns: {
        "repo_name": str or None,
        "confidence": "high" | "medium" | "low",
        "signals": [list of reasons],
        "candidates": [list of all matching repos with scores],
    }
    """
    workspace = config.get("workspace", {})
    workspace_path = workspace.get("path", ".")
    repos = workspace.get("repos", [])

    if not repos:
        return {"repo_name": None, "confidence": "low", "signals": ["No repos configured"], "candidates": []}

    # Combine all text for analysis
    text = f"{issue_data.get('title', '')} {issue_data.get('description', '')}"
    comments = issue_data.get("comments", [])
    for c in comments:
        if isinstance(c, dict):
            text += f" {c.get('body', '')}"

    # Score each repo
    scores = {r["name"]: 0 for r in repos}
    signals = {r["name"]: [] for r in repos}

    # Signal 1: File paths found in the bug that exist in a repo
    file_paths = extract_file_paths(text)
    for fp in file_paths:
        matching_repos = search_repos_for_file(workspace_path, repos, fp)
        for rn in matching_repos:
            scores[rn] += 10
            signals[rn].append(f"File path match: {fp}")

    # Signal 2: Repo name mentioned directly in the bug text
    text_lower = text.lower()
    for repo in repos:
        name_lower = repo["name"].lower()
        if name_lower in text_lower:
            scores[repo["name"]] += 8
            signals[repo["name"]].append(f"Repo name mentioned in text: {repo['name']}")
        # Also check git remote URL components
        remote = repo.get("git_remote", "")
        if remote:
            repo_slug = remote.rstrip(".git").split("/")[-1].lower()
            if repo_slug in text_lower:
                scores[repo["name"]] += 8
                signals[repo["name"]].append(f"Remote slug mentioned: {repo_slug}")

    # Signal 3: Jira component/label hints
    labels = issue_data.get("labels", [])
    for label in labels:
        label_lower = label.lower() if isinstance(label, str) else ""
        for repo in repos:
            if repo["name"].lower() in label_lower or label_lower in repo["name"].lower():
                scores[repo["name"]] += 6
                signals[repo["name"]].append(f"Label match: {label}")

    # Signal 4: Technology stack matching
    for repo in repos:
        test_cmd = repo.get("test_command", "")
        if "go test" in test_cmd or "go build" in (repo.get("build_command", "")):
            # Go repo — check for Go signals
            for pattern in REPO_SIGNALS["go_patterns"]:
                if re.search(pattern, text):
                    scores[repo["name"]] += 3
                    signals[repo["name"]].append(f"Go stack trace pattern: {pattern}")
                    break
        elif "pytest" in test_cmd or "python" in test_cmd:
            for pattern in REPO_SIGNALS["python_patterns"]:
                if re.search(pattern, text):
                    scores[repo["name"]] += 3
                    signals[repo["name"]].append(f"Python stack trace pattern: {pattern}")
                    break
        elif "nx" in test_cmd or "angular" in test_cmd.lower():
            for pattern in REPO_SIGNALS["angular_patterns"]:
                if re.search(pattern, text):
                    scores[repo["name"]] += 3
                    signals[repo["name"]].append(f"Angular/TS pattern: {pattern}")
                    break

    # Sort by score
    candidates = sorted(
        [{"name": name, "score": score, "signals": signals[name]} for name, score in scores.items()],
        key=lambda x: x["score"],
        reverse=True,
    )

    # Determine winner
    if not candidates or candidates[0]["score"] == 0:
        return {
            "repo_name": None,
            "confidence": "low",
            "signals": ["No signals matched any configured repo"],
            "candidates": candidates,
        }

    winner = candidates[0]
    runner_up = candidates[1] if len(candidates) > 1 else {"score": 0}

    # Confidence based on score gap
    if winner["score"] >= 10 and winner["score"] > runner_up["score"] * 2:
        confidence = "high"
    elif winner["score"] >= 5:
        confidence = "medium"
    else:
        confidence = "low"

    return {
        "repo_name": winner["name"],
        "confidence": confidence,
        "signals": winner["signals"],
        "candidates": candidates,
    }


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/repo_detector.py [detect|list-repos] [ISSUE_KEY] [--path CONFIG_PATH]")
        sys.exit(1)

    command = sys.argv[1]
    path = None
    if "--path" in sys.argv:
        idx = sys.argv.index("--path")
        if idx + 1 < len(sys.argv):
            path = sys.argv[idx + 1]

    config = load_config(path)

    if command == "list-repos":
        repos = config.get("workspace", {}).get("repos", [])
        print(f"Configured repos ({len(repos)}):")
        for r in repos:
            print(f"  - {r['name']}: {r['path']}")
        sys.exit(0)

    elif command == "detect":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/repo_detector.py detect <ISSUE_KEY>")
            sys.exit(1)
        issue_key = sys.argv[2]

        # Load issue data
        issue_dir = Path(f".claude/fixpilot/issues/{issue_key}")
        issue_json = issue_dir / "issue.json"
        if issue_json.exists():
            issue_data = json.loads(issue_json.read_text())
        else:
            # Try reading from issue.md as fallback
            issue_md = issue_dir / "issue.md"
            if issue_md.exists():
                issue_data = {"title": "", "description": issue_md.read_text(), "labels": []}
            else:
                print(f"No issue data found at {issue_dir}/. Run issue_tracker.py fetch first.")
                sys.exit(1)

        result = detect_repo(issue_data, config)

        # Write result
        output_path = issue_dir / "repo_detection.json"
        issue_dir.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, indent=2))

        print(f"Detected repo: {result['repo_name']} (confidence: {result['confidence']})")
        print(f"Signals:")
        for s in result["signals"]:
            print(f"  - {s}")
        if len(result["candidates"]) > 1:
            print(f"All candidates:")
            for c in result["candidates"]:
                print(f"  {c['name']}: score={c['score']}")

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
